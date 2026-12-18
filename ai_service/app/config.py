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
    rag_mode: str  # dense | sparse | hybrid | hybrid_rerank (choix S3 : hybrid)
    candidates: int  # offres gardées après la fusion RRF, envoyées au reranker
    neighbours: int  # offres voisines gardées au final
    rrf_k: int
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    llm_max_tokens: int


def get_settings() -> Settings:
    load_env()
    return Settings(
        embedding_model=os.environ.get("EMBEDDING_MODEL") or "BAAI/bge-small-en-v1.5",
        reranker_model=os.environ.get("RERANKER_MODEL") or "cross-encoder/ms-marco-MiniLM-L-6-v2",
        chunk_strategy=os.environ.get("CHUNK_STRATEGY") or "tokens_256",
        rag_mode=os.environ.get("RAG_MODE") or "hybrid",
        candidates=int(os.environ.get("RAG_CANDIDATES") or 20),
        neighbours=int(os.environ.get("RAG_NEIGHBOURS") or 10),
        rrf_k=int(os.environ.get("RRF_K") or 60),
        llm_base_url=os.environ.get("LLM_BASE_URL") or "http://localhost:11434/v1",
        llm_model=os.environ.get("LLM_MODEL") or "qwen2.5:3b",
        llm_api_key=os.environ.get("LLM_API_KEY") or "ollama",
        llm_max_tokens=int(os.environ.get("LLM_MAX_TOKENS") or 220),
    )
