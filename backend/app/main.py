"""API principale de JobCheck (port 8000) — séance 4.

Endpoints :
    GET  /health                       état de l'API, de la base et du microservice IA
    POST /api/v1/chat/sync             analyse complète, réponse JSON unique
    POST /api/v1/chat/stream           analyse en streaming SSE (sources, verdict, tokens, metadata, done)
    GET  /api/v1/history               dernières analyses (filtrables par session)
    GET  /api/v1/history/{analysis_id} une analyse complète avec ses sources

Lancement :
    uvicorn backend.app.main:app --port 8000 --reload
Documentation interactive : http://localhost:8000/docs
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import persistence
from backend.app.ai_client import AIClient, AIServiceUnavailable
from backend.app.config import ApiSettings, get_api_settings
from backend.app.database import create_tables, make_engine, make_sessionmaker
from backend.app.schemas import AnalysisResponse, AnalyzeRequest, ErrorResponse, HealthResponse, HistoryItem


def sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


def create_app(settings: ApiSettings | None = None, ai_client: AIClient | None = None) -> FastAPI:
    settings = settings or get_api_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = make_engine(settings.database_url)
        app.state.sessionmaker = make_sessionmaker(app.state.engine)
        app.state.ai = ai_client or AIClient(settings.ai_service_url, settings.ai_timeout_s)
        await create_tables(app.state.engine)
        yield
        await app.state.engine.dispose()

    app = FastAPI(
        title="JobCheck API",
        version="0.4.0",
        description="Détection d'offres d'emploi frauduleuses par RAG : verdict, signaux d'alerte, offres similaires.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"], allow_headers=["*"]
    )

    # ---------- Gestion des erreurs : toujours un JSON lisible ----------

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"champ": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "Requête invalide", "detail": details})

    @app.exception_handler(AIServiceUnavailable)
    async def ai_unavailable(request: Request, exc: AIServiceUnavailable) -> JSONResponse:
        return JSONResponse(status_code=503, content={"error": "Service d'analyse indisponible", "detail": str(exc)})

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=500, content={"error": "Erreur interne", "detail": type(exc).__name__})

    # ---------- Dépendances ----------

    async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
        async with request.app.state.sessionmaker() as session:
            yield session

    def get_ai(request: Request) -> AIClient:
        return request.app.state.ai

    errors: dict[int | str, dict[str, Any]] = {422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}

    # ---------- Endpoints ----------

    @app.get("/health", response_model=HealthResponse, tags=["système"])
    async def health(request: Request, ai: AIClient = Depends(get_ai)) -> HealthResponse:
        try:
            async with request.app.state.sessionmaker() as session:
                await session.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        ai_health = await ai.health()
        ok = db_ok and ai_health is not None
        return HealthResponse(
            status="ok" if ok else "degraded",
            database=db_ok,
            ai_service=ai_health is not None,
            models_loaded=(ai_health or {}).get("models_loaded"),
        )

    @app.post("/api/v1/chat/sync", response_model=AnalysisResponse, responses=errors, tags=["analyse"])
    async def chat_sync(
        body: AnalyzeRequest, ai: AIClient = Depends(get_ai), session: AsyncSession = Depends(get_session)
    ) -> AnalysisResponse:
        recorder = persistence.AnalysisRecorder(body.offer_text, body.session_id)
        async for event in ai.analyze(body.offer_text):
            recorder.add(event)
        return AnalysisResponse.model_validate(await persistence.save(session, recorder))

    @app.post(
        "/api/v1/chat/stream", responses={**errors, 200: {"content": {"text/event-stream": {}}}}, tags=["analyse"]
    )
    async def chat_stream(body: AnalyzeRequest, request: Request, ai: AIClient = Depends(get_ai)) -> StreamingResponse:
        recorder = persistence.AnalysisRecorder(body.offer_text, body.session_id)

        async def stream() -> AsyncIterator[str]:
            try:
                async for event in ai.analyze(body.offer_text):
                    if event.get("type") == "done":
                        break
                    recorder.add(event)
                    yield sse(event)
            except AIServiceUnavailable as exc:
                recorder.status, recorder.error = "error", str(exc)
                yield sse({"type": "error", "data": "Service d'analyse indisponible"})
            except asyncio.CancelledError:  # le candidat a cliqué sur Stop ou fermé la page
                recorder.status = "aborted"
                raise
            finally:
                async with request.app.state.sessionmaker() as session:
                    await asyncio.shield(persistence.save(session, recorder))
            yield sse({"type": "done", "data": {"analysis_id": str(recorder.id)}})

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )

    @app.get("/api/v1/history", response_model=list[HistoryItem], tags=["historique"])
    async def history(
        session_id: uuid.UUID | None = None,
        limit: int = Query(20, ge=1, le=100),
        session: AsyncSession = Depends(get_session),
    ) -> list[HistoryItem]:
        rows = await persistence.list_history(session, session_id, limit)
        return [
            HistoryItem.model_validate(
                {
                    "id": a.id,
                    "excerpt": a.offer_text[:120],
                    "risk_score": a.risk_score,
                    "risk_level": a.risk_level,
                    "status": a.status,
                    "created_at": a.created_at,
                }
            )
            for a in rows
        ]

    @app.get(
        "/api/v1/history/{analysis_id}",
        response_model=AnalysisResponse,
        responses={404: {"model": ErrorResponse}},
        tags=["historique"],
    )
    async def history_detail(analysis_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> AnalysisResponse:
        analysis = await persistence.get_analysis(session, analysis_id)
        if analysis is None:
            raise HTTPException(status_code=404, detail="Analyse introuvable")
        return AnalysisResponse.model_validate(analysis)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    return app


app = create_app()
