"""Microservice IA de JobCheck (port 8001).

Il charge les modèles UNE SEULE FOIS au démarrage, puis diffuse l'analyse d'une offre en SSE.
Seule l'API principale (backend) l'appelle ; le frontend ne le voit jamais.

Lancement :
    uvicorn ai_service.app.main:app --port 8001
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ai_service.app.config import get_settings
from ai_service.app.services import rag_engine
from ai_service.app.services.rag_engine import MIN_QUERY_CHARS, query_rag


class AnalyzeRequest(BaseModel):
    offer_text: str = Field(min_length=MIN_QUERY_CHARS, max_length=20_000)


def sse_format(event: dict) -> str:
    """Un événement au format SSE : nom de l'événement + données JSON (avec le champ type)."""
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


async def event_stream(offer_text: str) -> AsyncIterator[str]:
    try:
        async for event in query_rag(offer_text):
            yield sse_format(event)
    except Exception as exc:  # l'API principale reçoit une erreur lisible au lieu d'une coupure
        yield sse_format({"type": "error", "data": f"Analyse impossible : {exc}"})
        yield sse_format({"type": "done"})


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.models_loaded = False
    try:
        # Chargement unique des modèles : les requêtes suivantes ne paient plus ce temps.
        await asyncio.to_thread(
            rag_engine._models, settings.embedding_model, settings.reranker_model, settings.rag_mode == "hybrid_rerank"
        )
        app.state.models_loaded = True
    except Exception as exc:  # le service démarre quand même ; /health le signale
        print(f"[ai_service] modèles non chargés : {exc}")
    yield


def create_app(load_models: bool = True) -> FastAPI:
    app = FastAPI(title="JobCheck — microservice IA", version="0.4.0", lifespan=lifespan if load_models else None)
    app.state.models_loaded = not load_models

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "models_loaded": app.state.models_loaded, "llm_model": get_settings().llm_model}

    @app.post("/analyze/stream")
    async def analyze_stream(request: AnalyzeRequest) -> StreamingResponse:
        return StreamingResponse(
            event_stream(request.offer_text),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


app = create_app()
