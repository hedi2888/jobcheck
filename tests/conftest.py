"""Fixtures partagées par les tests du microservice IA et des scripts (séance 6).

Aucun test n'a besoin de Docker, de PostgreSQL, d'un modèle d'embedding ni d'Ollama :
la base, les modèles et le LLM sont remplacés par les faux objets définis ici.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from unittest.mock import MagicMock

import httpx
import pytest

from ai_service.app.services.llm import LLMError
from ai_service.app.services.retrieval import Neighbour

SCAM = "Work from home and earn 5000 dollars a week. Pay a small registration fee on WhatsApp to start."


class FakeLLM:
    """Faux LLM : renvoie des morceaux de texte fixés, ou échoue comme un Ollama hors ligne."""

    def __init__(self, pieces: list[str] | None = None, fail: bool = False) -> None:
        self.pieces = pieces or ["Le risque ", "est élevé [1]."]
        self.fail = fail
        self.calls = 0

    async def stream_chat(self, messages, max_tokens=220, temperature=0.1):
        self.calls += 1
        if self.fail:
            raise LLMError("hors ligne")
        for piece in self.pieces:
            yield piece


@pytest.fixture
def scam_offer() -> str:
    return SCAM


@pytest.fixture
def fake_llm() -> Callable[..., FakeLLM]:
    """Fabrique de faux LLM : fake_llm(), fake_llm(["Voir [9]."]), fake_llm(fail=True)."""
    return FakeLLM


@pytest.fixture
def neighbours() -> list[Neighbour]:
    """10 offres voisines : les 8 premières sont frauduleuses."""
    return [Neighbour(i, i <= 8, i, f"chunk {i}") for i in range(1, 11)]


@pytest.fixture
def fake_retrieve(neighbours):
    """Remplace la recherche en base par une liste fixe de voisines."""

    def retrieve(query, settings):
        return neighbours

    return retrieve


@pytest.fixture
def sse_transport() -> Callable[..., httpx.MockTransport]:
    """Faux serveur compatible OpenAI qui diffuse des morceaux de texte en SSE."""

    def make(pieces: list[str], status: int = 200) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            if status != 200:
                return httpx.Response(status, text="erreur simulée")
            lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}" for p in pieces]
            body = "\n\n".join([*lines, "data: [DONE]"]) + "\n\n"
            return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

        return httpx.MockTransport(handler)

    return make


@pytest.fixture
def fake_conn() -> Callable[..., MagicMock]:
    """Fausse connexion psycopg : fake_conn(rows) renvoie `rows` à chaque fetchall et garde les requêtes."""

    def make(rows: list[tuple] | None = None) -> MagicMock:
        cursor = MagicMock()
        cursor.fetchall.return_value = rows or []
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        conn.cursor_mock = cursor  # accès direct au curseur dans les assertions
        return conn

    return make
