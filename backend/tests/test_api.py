"""Tests de l'API principale : faux microservice IA + base SQLite en mémoire (ni Docker, ni modèle, ni LLM)."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.ai_client import AIServiceUnavailable
from backend.app.config import ApiSettings, to_async_url
from backend.app.main import create_app

SCAM = "Work from home and earn 5000 dollars a week. Pay a small registration fee on WhatsApp to start."

EVENTS = [
    {"type": "sources", "data": [
        {"rank": 1, "job_id": 17400, "fraudulent": True, "excerpt": "weekly jobs, part time workers",
         "dense_score": 0.78, "sparse_score": 0.2, "rrf_score": 0.03, "rerank_score": None, "chunk_id": 5},
        {"rank": 2, "job_id": 3167, "fraudulent": True, "excerpt": "earn money working from home",
         "dense_score": 0.74, "sparse_score": None, "rrf_score": 0.016, "rerank_score": None, "chunk_id": 9},
    ]},
    {"type": "verdict", "data": {"risk_score": 0.95, "risk_level": "eleve", "signals": [
        {"code": "payment_request", "label": "Demande de paiement au candidat", "weight": 0.4,
         "evidence": "registration fee"}]}},
    {"type": "token", "data": "Le risque est ÉLEVÉ "},
    {"type": "token", "data": "[1]."},
    {"type": "metadata", "data": {"retrieval_ms": 120, "scoring_ms": 0, "llm_ms": 900, "total_ms": 1050,
                                  "ttft_ms": 300, "model": "qwen2.5:3b", "invalid_citations": []}},
    {"type": "done"},
]


class FakeAI:
    def __init__(self, events=EVENTS, down=False):
        self.events, self.down = events, down

    async def health(self):
        return None if self.down else {"status": "ok", "models_loaded": True}

    async def analyze(self, offer_text):
        if self.down:
            raise AIServiceUnavailable("hors ligne")
        for event in self.events:
            yield event


def make_client(ai=None) -> TestClient:
    settings = ApiSettings(database_url="sqlite+aiosqlite:///:memory:", ai_service_url="http://fake",
                           cors_origins=["http://localhost:5173"])
    return TestClient(create_app(settings, ai or FakeAI()))


@pytest.fixture
def client():
    with make_client() as c:
        yield c


def read_sse(response) -> list[dict]:
    return [json.loads(line[len("data: "):]) for line in response.text.splitlines() if line.startswith("data: ")]


# ---------- /health ----------

def test_health_ok(client):
    body = client.get("/health").json()
    assert body == {"status": "ok", "database": True, "ai_service": True, "models_loaded": True}


def test_health_degraded_when_ai_is_down():
    with make_client(FakeAI(down=True)) as c:
        body = c.get("/health").json()
    assert body["status"] == "degraded" and body["ai_service"] is False and body["database"] is True


# ---------- Validation (DTOs Pydantic) ----------

@pytest.mark.parametrize("payload", [{}, {"offer_text": "trop court"}, {"offer_text": " " * 50},
                                     {"offer_text": SCAM, "session_id": "pas-un-uuid"}])
def test_invalid_requests_return_422(client, payload):
    response = client.post("/api/v1/chat/sync", json=payload)
    assert response.status_code == 422
    assert response.json()["error"] == "Requête invalide"


def test_too_long_offer_is_rejected(client):
    assert client.post("/api/v1/chat/sync", json={"offer_text": "a" * 20_001}).status_code == 422


# ---------- /chat/sync ----------

def test_sync_returns_full_analysis(client):
    body = client.post("/api/v1/chat/sync", json={"offer_text": SCAM}).json()
    assert body["risk_level"] == "eleve" and body["risk_score"] == 0.95
    assert body["explanation"] == "Le risque est ÉLEVÉ [1]."
    assert [s["rank"] for s in body["sources"]] == [1, 2]
    assert body["signals"][0]["code"] == "payment_request"
    assert body["status"] == "completed" and body["ttft_ms"] == 300


def test_sync_returns_503_when_ai_is_down():
    with make_client(FakeAI(down=True)) as c:
        response = c.post("/api/v1/chat/sync", json={"offer_text": SCAM})
    assert response.status_code == 503
    assert response.json()["error"] == "Service d'analyse indisponible"


# ---------- /chat/stream (SSE) ----------

def test_stream_is_server_sent_events(client):
    response = client.post("/api/v1/chat/stream", json={"offer_text": SCAM})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: token" in response.text


def test_stream_events_order_and_done_carries_analysis_id(client):
    events = read_sse(client.post("/api/v1/chat/stream", json={"offer_text": SCAM}))
    types = [e["type"] for e in events]
    assert types == ["sources", "verdict", "token", "token", "metadata", "done"]
    analysis_id = events[-1]["data"]["analysis_id"]
    saved = client.get(f"/api/v1/history/{analysis_id}").json()
    assert saved["explanation"] == "Le risque est ÉLEVÉ [1]." and len(saved["sources"]) == 2


def test_stream_reports_error_when_ai_is_down():
    with make_client(FakeAI(down=True)) as c:
        events = read_sse(c.post("/api/v1/chat/stream", json={"offer_text": SCAM}))
        saved = c.get(f"/api/v1/history/{events[-1]['data']['analysis_id']}").json()
    assert [e["type"] for e in events] == ["error", "done"]
    assert saved["status"] == "error"


# ---------- /history ----------

def test_history_lists_latest_first_and_filters_by_session(client):
    mine = str(uuid.uuid4())
    client.post("/api/v1/chat/sync", json={"offer_text": SCAM, "session_id": mine})
    client.post("/api/v1/chat/sync", json={"offer_text": SCAM + " Second offer."})
    assert len(client.get("/api/v1/history").json()) == 2
    items = client.get("/api/v1/history", params={"session_id": mine}).json()
    assert len(items) == 1 and items[0]["risk_level"] == "eleve"


def test_history_limit_is_validated(client):
    assert client.get("/api/v1/history", params={"limit": 0}).status_code == 422


def test_unknown_analysis_returns_404(client):
    response = client.get(f"/api/v1/history/{uuid.uuid4()}")
    assert response.status_code == 404 and response.json()["error"] == "Analyse introuvable"


# ---------- Divers ----------

def test_cors_allows_frontend_origin(client):
    response = client.options("/api/v1/chat/sync", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_swagger_documents_all_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/api/v1/chat/sync", "/api/v1/chat/stream", "/api/v1/history"} <= set(paths)


def test_database_url_is_converted_to_async_driver():
    assert to_async_url("postgresql://u:p@localhost:5432/db") == "postgresql+asyncpg://u:p@localhost:5432/db"
