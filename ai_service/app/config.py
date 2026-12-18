"""Configuration du microservice IA, lue dans les variables d'environnement (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from scripts.db import load_env


@dataclass(frozen=True)
class Settings:
    embedding_model: str
    reranker_model: str
    chunk_strategy: str
    candidates: int  # offres gardées après la fusion RRF, envoyées au reranker
    neighbours: int  # offres voisines gardées après le reranker
    rrf_k: int


def get_settings() -> Settings:
    load_env()
    return Settings(
        embedding_model=os.environ.get("EMBEDDING_MODEL") or "BAAI/bge-small-en-v1.5",
        reranker_model=os.environ.get("RERANKER_MODEL") or "cross-encoder/ms-marco-MiniLM-L-6-v2",
        chunk_strategy=os.environ.get("CHUNK_STRATEGY") or "tokens_256",
        candidates=int(os.environ.get("RAG_CANDIDATES", 20)),
        neighbours=int(os.environ.get("RAG_NEIGHBOURS", 10)),
        rrf_k=int(os.environ.get("RRF_K", 60)),
    )
