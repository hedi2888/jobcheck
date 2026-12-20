"""Tests des routes de l'API principale (séances 4 et 6) : /health, /chat (sync et SSE), /history.

Fixtures (client, faux microservice IA, lecture SSE) : backend/tests/conftest.py.
"""

import uuid
from unittest.mock import AsyncMock

import pytest

from backend.app.config import to_async_url

# ---------- /health ----------


def test_health_ok(client):
    body = client.get("/health").json()
    assert body == {"status": "ok", "database": True, "ai_service": True, "models_loaded": True}


def test_health_degraded_when_ai_is_down(client_ai_down):
    body = client_ai_down.get("/health").json()
    assert body["status"] == "degraded" and body["ai_service"] is False and body["database"] is True


def test_health_reports_models_not_loaded(make_client, fake_ai):
    ai = fake_ai()
    ai.health = AsyncMock(return_value={"status": "ok", "models_loaded": False})
    with make_client(ai) as c:
        body = c.get("/health").json()
    ai.health.assert_awaited_once()
    assert body["status"] == "ok" and body["models_loaded"] is False


# ---------- Validation (DTOs Pydantic) ----------


@pytest.mark.parametrize(
    "payload",
    [{}, {"offer_text": "trop court"}, {"offer_text": " " * 50}, {"offer_text": "x" * 40, "session_id": "pas-un-uuid"}],
)
def test_invalid_requests_return_422(client, payload):
    response = client.post("/api/v1/chat/sync", json=payload)
    assert response.status_code == 422
    assert response.json()["error"] == "Requête invalide"


def test_422_names_the_invalid_field(client):
    details = client.post("/api/v1/chat/sync", json={"offer_text": "trop court"}).json()["detail"]
    assert details[0]["champ"] == "offer_text"


def test_too_long_offer_is_rejected(client):
    assert client.post("/api/v1/chat/sync", json={"offer_text": "a" * 20_001}).status_code == 422


# ---------- /chat/sync ----------


def test_sync_returns_full_analysis(client, scam_offer):
    body = client.post("/api/v1/chat/sync", json={"offer_text": scam_offer}).json()
    assert body["risk_level"] == "eleve" and body["risk_score"] == 0.95
    assert body["explanation"] == "Le risque est ÉLEVÉ [1]."
    assert [s["rank"] for s in body["sources"]] == [1, 2]
    assert body["signals"][0]["code"] == "payment_request"
    assert body["status"] == "completed" and body["ttft_ms"] == 300


def test_sync_returns_503_when_ai_is_down(client_ai_down, scam_offer):
    response = client_ai_down.post("/api/v1/chat/sync", json={"offer_text": scam_offer})
    assert response.status_code == 503
    assert response.json()["error"] == "Service d'analyse indisponible"


# ---------- /chat/stream (SSE) ----------


def test_stream_is_server_sent_events(client, scam_offer):
    response = client.post("/api/v1/chat/stream", json={"offer_text": scam_offer})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert "event: token" in response.text


def test_stream_events_order_and_done_carries_analysis_id(client, scam_offer, read_sse):
    events = read_sse(client.post("/api/v1/chat/stream", json={"offer_text": scam_offer}))
    assert [e["type"] for e in events] == ["sources", "verdict", "token", "token", "metadata", "done"]
    saved = client.get(f"/api/v1/history/{events[-1]['data']['analysis_id']}").json()
    assert saved["explanation"] == "Le risque est ÉLEVÉ [1]." and len(saved["sources"]) == 2


def test_stream_reports_error_when_ai_is_down(client_ai_down, scam_offer, read_sse):
    events = read_sse(client_ai_down.post("/api/v1/chat/stream", json={"offer_text": scam_offer}))
    saved = client_ai_down.get(f"/api/v1/history/{events[-1]['data']['analysis_id']}").json()
    assert [e["type"] for e in events] == ["error", "done"]
    assert saved["status"] == "error"


# ---------- /history ----------


def test_history_lists_latest_first_and_filters_by_session(client, scam_offer):
    mine = str(uuid.uuid4())
    client.post("/api/v1/chat/sync", json={"offer_text": scam_offer, "session_id": mine})
    client.post("/api/v1/chat/sync", json={"offer_text": scam_offer + " Second offer."})
    everything = client.get("/api/v1/history").json()
    assert len(everything) == 2 and everything[0]["excerpt"].endswith("Second offer.")
    items = client.get("/api/v1/history", params={"session_id": mine}).json()
    assert len(items) == 1 and items[0]["risk_level"] == "eleve"


def test_history_limit_is_validated(client):
    assert client.get("/api/v1/history", params={"limit": 0}).status_code == 422


def test_unknown_analysis_returns_404(client):
    response = client.get(f"/api/v1/history/{uuid.uuid4()}")
    assert response.status_code == 404 and response.json()["error"] == "Analyse introuvable"


# ---------- Divers ----------


def test_cors_allows_frontend_origin(client):
    response = client.options(
        "/api/v1/chat/sync", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_swagger_documents_all_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/api/v1/chat/sync", "/api/v1/chat/stream", "/api/v1/history"} <= set(paths)


def test_database_url_is_converted_to_async_driver():
    assert to_async_url("postgresql://u:p@localhost:5432/db") == "postgresql+asyncpg://u:p@localhost:5432/db"
