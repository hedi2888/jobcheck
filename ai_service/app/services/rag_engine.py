"""Orchestrateur RAG de JobCheck (séance 3) : query_rag(query) -> AsyncGenerator d'événements.

Ordre des événements, pensé pour le streaming SSE des séances 4 et 5 :
    {"type": "sources",  "data": [offres similaires citées, avec leurs scores]}
    {"type": "verdict",  "data": {"risk_score", "risk_level", "signals"}}
    {"type": "token",    "data": "morceau de l'explication"}      (répété)
    {"type": "error",    "data": "..."}                           (seulement si le LLM échoue)
    {"type": "metadata", "data": {latences par étape, TTFT, modèle, citations invalides}}
    {"type": "done"}

Le verdict est calculé AVANT le LLM : si le LLM est indisponible, le candidat a quand même
le niveau de risque, les signaux et les offres similaires (dégradation gracieuse).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from dataclasses import asdict
from functools import lru_cache

from ai_service.app.config import Settings, get_settings
from ai_service.app.services.llm import LLMClient, LLMError
from ai_service.app.services.prompt import CITED_NEIGHBOURS, build_messages, invalid_citations
from ai_service.app.services.retrieval import Neighbour, find_neighbours
from ai_service.app.services.scoring import detect_signals, risk_score

MIN_QUERY_CHARS = 30


@lru_cache(maxsize=1)
def _models(embedding_model: str, reranker_model: str, with_reranker: bool):
    """Charge les modèles une seule fois (plusieurs secondes au premier appel)."""
    from sentence_transformers import CrossEncoder, SentenceTransformer

    embedder = SentenceTransformer(embedding_model)
    reranker = CrossEncoder(reranker_model) if with_reranker else None
    return embedder, reranker


def _retrieve(query: str, settings: Settings) -> list[Neighbour]:
    """Partie synchrone (base + modèles), exécutée dans un thread pour ne pas bloquer l'API."""
    from scripts.db import connect

    embedder, reranker = _models(
        settings.embedding_model, settings.reranker_model, settings.rag_mode == "hybrid_rerank"
    )
    with connect() as conn:
        return find_neighbours(
            conn,
            embedder,
            query,
            settings.chunk_strategy,
            mode=settings.rag_mode,
            reranker=reranker,
            candidates=settings.candidates,
            neighbours=settings.neighbours,
            rrf_k=settings.rrf_k,
        )


def _source(rank: int, n: Neighbour) -> dict:
    data = asdict(n)
    data["rank"] = rank
    data["excerpt"] = " ".join(n.content.split())[:400]
    del data["content"]
    return data


async def query_rag(
    query: str,
    settings: Settings | None = None,
    retrieve=None,
    llm: LLMClient | None = None,
) -> AsyncGenerator[dict, None]:
    """Analyse une offre et diffuse le résultat événement par événement.

    `retrieve` et `llm` peuvent être remplacés par des faux dans les tests (aucune base, aucun LLM).
    """
    query = (query or "").strip()
    if len(query) < MIN_QUERY_CHARS:
        raise ValueError(f"L'offre doit contenir au moins {MIN_QUERY_CHARS} caractères.")

    settings = settings or get_settings()
    retrieve = retrieve or _retrieve
    llm = llm or LLMClient(settings.llm_base_url, settings.llm_model, settings.llm_api_key)
    timings: dict[str, int] = {}
    start = time.perf_counter()

    # 1. Recherche des offres voisines (dense + lexicale + RRF)
    t = time.perf_counter()
    neighbours = await asyncio.to_thread(retrieve, query, settings)
    timings["retrieval_ms"] = round((time.perf_counter() - t) * 1000)
    yield {"type": "sources", "data": [_source(i, n) for i, n in enumerate(neighbours[:CITED_NEIGHBOURS], 1)]}

    # 2. Verdict déterministe (sans LLM)
    t = time.perf_counter()
    signals = detect_signals(query)
    score, level = risk_score([n.fraudulent for n in neighbours], signals)
    timings["scoring_ms"] = round((time.perf_counter() - t) * 1000)
    yield {
        "type": "verdict",
        "data": {"risk_score": score, "risk_level": level, "signals": [asdict(s) for s in signals]},
    }

    # 3. Explication par le LLM, en streaming
    t = time.perf_counter()
    ttft_ms = None
    explanation: list[str] = []
    try:
        async for piece in llm.stream_chat(
            build_messages(query, score, level, signals, neighbours), max_tokens=settings.llm_max_tokens
        ):
            if ttft_ms is None:
                ttft_ms = round((time.perf_counter() - start) * 1000)
            explanation.append(piece)
            yield {"type": "token", "data": piece}
    except LLMError as exc:
        yield {"type": "error", "data": f"Explication indisponible : {exc}"}
    timings["llm_ms"] = round((time.perf_counter() - t) * 1000)

    text = "".join(explanation)
    yield {
        "type": "metadata",
        "data": {
            **timings,
            "total_ms": round((time.perf_counter() - start) * 1000),
            "ttft_ms": ttft_ms,
            "model": settings.llm_model,
            "rag_mode": settings.rag_mode,
            "output_chunks": len(explanation),
            "invalid_citations": invalid_citations(text, len(neighbours)),
        },
    }
    yield {"type": "done"}
