"""Fixtures partagées par les tests de l'API principale (séance 6).

Le microservice IA est remplacé par FakeAI et PostgreSQL par SQLite en mémoire :
ni Docker, ni modèle, ni LLM pendant les tests.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app.ai_client import AIServiceUnavailable
from backend.app.config import ApiSettings
from backend.app.main import create_app

SCAM = "Work from home and earn 5000 dollars a week. Pay a small registration fee on WhatsApp to start."

EVENTS = [
    {
        "type": "sources",
        "data": [
            {
                "rank": 1,
                "job_id": 17400,
                "fraudulent": True,
                "excerpt": "weekly jobs, part time workers",
                "dense_score": 0.78,
                "sparse_score": 0.2,
                "rrf_score": 0.03,
                "rerank_score": None,
                "chunk_id": 5,
            },
            {
                "rank": 2,
                "job_id": 3167,
                "fraudulent": True,
                "excerpt": "earn money working from home",
                "dense_score": 0.74,
                "sparse_score": None,
                "rrf_score": 0.016,
                "rerank_score": None,
                "chunk_id": 9,
            },
        ],
    },
    {
        "type": "verdict",
        "data": {
            "risk_score": 0.95,
            "risk_level": "eleve",
            "signals": [
                {
                    "code": "payment_request",
                    "label": "Demande de paiement au candidat",
                    "weight": 0.4,
                    "evidence": "registration fee",
                }
            ],
        },
    },
    {"type": "token", "data": "Le risque est ÉLEVÉ "},
    {"type": "token", "data": "[1]."},
    {
        "type": "metadata",
        "data": {
            "retrieval_ms": 120,
            "scoring_ms": 0,
            "llm_ms": 900,
            "total_ms": 1050,
            "ttft_ms": 300,
            "model": "qwen2.5:3b",
            "invalid_citations": [],
        },
    },
    {"type": "done"},
]


class FakeAI:
    """Faux microservice IA : rejoue EVENTS, ou se comporte comme un service arrêté."""

    def __init__(self, events=EVENTS, down=False):
        self.events, self.down = events, down

    async def health(self):
        return None if self.down else {"status": "ok", "models_loaded": True}

    async def analyze(self, offer_text):
        if self.down:
            raise AIServiceUnavailable("hors ligne")
        for event in self.events:
            yield event


@pytest.fixture
def fake_ai():
    """Fabrique de faux microservices IA : fake_ai(), fake_ai(down=True), fake_ai(events=[...])."""
    return FakeAI


@pytest.fixture
def scam_offer() -> str:
    return SCAM


@pytest.fixture
def make_client():
    """Fabrique d'API de test : make_client(), make_client(FakeAI(down=True))..."""

    def make(ai=None) -> TestClient:
        settings = ApiSettings(
            database_url="sqlite+aiosqlite:///:memory:",
            ai_service_url="http://fake",
            cors_origins=["http://localhost:5173"],
        )
        return TestClient(create_app(settings, ai or FakeAI()))

    return make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


@pytest.fixture
def client_ai_down(make_client):
    with make_client(FakeAI(down=True)) as c:
        yield c


@pytest.fixture
def read_sse():
    """Transforme une réponse SSE en liste d'événements (le JSON de chaque ligne `data:`)."""

    def read(response) -> list[dict]:
        return [json.loads(line[len("data: ") :]) for line in response.text.splitlines() if line.startswith("data: ")]

    return read
