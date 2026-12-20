"""Tests du client HTTP de l'API principale vers le microservice IA (lecture du flux SSE)."""

import json

import httpx
import pytest

from backend.app.ai_client import AIClient, AIServiceUnavailable


def ai_server(events: list[dict] | None = None, status: int = 200, health_status: int = 200) -> httpx.MockTransport:
    """Faux microservice IA : /health et /analyze/stream au format SSE (event + data JSON)."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(health_status, json={"status": "ok", "models_loaded": True})
        if status != 200:
            return httpx.Response(status, text="modèles non chargés")
        assert json.loads(request.content) == {"offer_text": "une offre"}
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events or [])
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    return httpx.MockTransport(handler)


async def collect(client: AIClient) -> list[dict]:
    return [event async for event in client.analyze("une offre")]


async def test_analyze_parses_each_sse_event():
    events = [{"type": "verdict", "data": {"risk_level": "faible"}}, {"type": "token", "data": "é"}, {"type": "done"}]
    assert await collect(AIClient("http://ia", transport=ai_server(events))) == events


async def test_multiline_data_is_joined():
    def handler(request):
        return httpx.Response(200, text='data: {"type": "token",\ndata:  "data": "ok"}\n\n')

    assert await collect(AIClient("http://ia", transport=httpx.MockTransport(handler))) == [
        {"type": "token", "data": "ok"}
    ]


async def test_http_error_becomes_ai_service_unavailable():
    with pytest.raises(AIServiceUnavailable, match="HTTP 503"):
        await collect(AIClient("http://ia", transport=ai_server(status=503)))


async def test_unreachable_service_becomes_ai_service_unavailable():
    def handler(request):
        raise httpx.ConnectError("connexion refusée")

    with pytest.raises(AIServiceUnavailable, match="injoignable"):
        await collect(AIClient("http://ia/", transport=httpx.MockTransport(handler)))


async def test_health_returns_body_or_none():
    assert (await AIClient("http://ia", transport=ai_server()).health())["models_loaded"] is True
    assert await AIClient("http://ia", transport=ai_server(health_status=500)).health() is None


async def test_health_is_none_when_unreachable():
    def handler(request):
        raise httpx.ConnectError("connexion refusée")

    assert await AIClient("http://ia", transport=httpx.MockTransport(handler)).health() is None
