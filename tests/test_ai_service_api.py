"""Tests du microservice IA (sans charger les modèles, query_rag remplacé par un faux)."""

import json

from fastapi.testclient import TestClient

from ai_service.app import main as ai_main


async def fake_query_rag(text):
    yield {"type": "verdict", "data": {"risk_score": 0.1, "risk_level": "faible", "signals": []}}
    yield {"type": "token", "data": "Aucun signal."}
    yield {"type": "done"}


async def failing_query_rag(text):
    raise RuntimeError("base injoignable")
    yield  # pragma: no cover


def test_sse_format_contains_event_name_and_type():
    chunk = ai_main.sse_format({"type": "token", "data": "é"})
    assert chunk.startswith("event: token\n") and chunk.endswith("\n\n")
    assert json.loads(chunk.split("data: ", 1)[1]) == {"type": "token", "data": "é"}


def test_analyze_stream_relays_events(monkeypatch):
    monkeypatch.setattr(ai_main, "query_rag", fake_query_rag)
    with TestClient(ai_main.create_app(load_models=False)) as client:
        response = client.post("/analyze/stream", json={"offer_text": "x" * 40})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert [line[7:] for line in response.text.splitlines() if line.startswith("event: ")] == [
        "verdict",
        "token",
        "done",
    ]


def test_analyze_stream_turns_crash_into_error_event(monkeypatch):
    monkeypatch.setattr(ai_main, "query_rag", failing_query_rag)
    with TestClient(ai_main.create_app(load_models=False)) as client:
        text = client.post("/analyze/stream", json={"offer_text": "x" * 40}).text
    assert "event: error" in text and "base injoignable" in text and "event: done" in text


def test_short_offer_is_rejected():
    with TestClient(ai_main.create_app(load_models=False)) as client:
        assert client.post("/analyze/stream", json={"offer_text": "court"}).status_code == 422


def test_health():
    with TestClient(ai_main.create_app(load_models=False)) as client:
        assert client.get("/health").json()["status"] == "ok"


# ---------- Démarrage : chargement unique des modèles (lifespan) ----------


def test_models_are_loaded_once_at_startup(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_main.rag_engine, "_models", lambda *args: calls.append(args) or ("embedder", None))
    with TestClient(ai_main.create_app(load_models=True)) as client:
        client.get("/health")
        body = client.get("/health").json()
    assert body["models_loaded"] is True and len(calls) == 1


def test_service_starts_even_if_models_fail_to_load(monkeypatch):
    def broken(*args):
        raise OSError("modèle introuvable")

    monkeypatch.setattr(ai_main.rag_engine, "_models", broken)
    with TestClient(ai_main.create_app(load_models=True)) as client:
        body = client.get("/health").json()
    assert body["status"] == "ok" and body["models_loaded"] is False
