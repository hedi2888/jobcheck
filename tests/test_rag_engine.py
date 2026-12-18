"""Tests du client LLM, du prompt et de l'orchestrateur RAG (aucune base, aucun modèle, aucun LLM réel)."""

import asyncio
import json

import httpx
import pytest

from ai_service.app.config import get_settings
from ai_service.app.services.llm import LLMClient, LLMError
from ai_service.app.services.prompt import build_messages, invalid_citations
from ai_service.app.services.rag_engine import query_rag
from ai_service.app.services.retrieval import Neighbour
from ai_service.app.services.scoring import detect_signals

SCAM = "Work from home and earn 5000 dollars a week. Pay a small registration fee on WhatsApp to start."


# ---------- Faux LLM au format OpenAI (flux SSE) ----------

def sse_transport(pieces: list[str], status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status, text="erreur simulée")
        lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}" for p in pieces]
        body = "\n\n".join([*lines, "data: [DONE]"]) + "\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    return httpx.MockTransport(handler)


def collect(agen):
    async def _run():
        return [item async for item in agen]

    return asyncio.run(_run())


def test_llm_client_streams_tokens_in_order():
    client = LLMClient("http://fake/v1", "m", transport=sse_transport(["Risque ", "élevé", "."]))
    assert collect(client.stream_chat([{"role": "user", "content": "x"}])) == ["Risque ", "élevé", "."]


def test_llm_client_raises_on_http_error():
    client = LLMClient("http://fake/v1", "m", transport=sse_transport([], status=500))
    with pytest.raises(LLMError):
        collect(client.stream_chat([{"role": "user", "content": "x"}]))


# ---------- Prompt ----------

def neighbours():
    return [Neighbour(1, True, 11, "Pay the training fee to start"), Neighbour(2, False, 22, "Senior engineer")]


def test_prompt_contains_verdict_signals_and_numbered_neighbours():
    messages = build_messages(SCAM, 0.82, "eleve", detect_signals(SCAM), neighbours())
    user = messages[1]["content"]
    assert "ÉLEVÉ" in user and "0.82" in user
    assert "Demande de paiement" in user
    assert "[1] Offre FRAUDULEUSE" in user and "[2] Offre légitime" in user


def test_prompt_forbids_inventing():
    assert "N'invente aucun fait" in build_messages(SCAM, 0.1, "faible", [], [])[0]["content"]


def test_invalid_citations_are_detected():
    assert invalid_citations("Comme [1] et [3], voir aussi [7].", n_sources=2) == [3, 7]
    assert invalid_citations("Comme [1].", n_sources=10) == []


# ---------- Orchestrateur ----------

class FakeLLM:
    def __init__(self, pieces=None, fail=False):
        self.pieces, self.fail = pieces or ["Le risque ", "est élevé [1]."], fail

    async def stream_chat(self, messages, max_tokens=220, temperature=0.1):
        if self.fail:
            raise LLMError("hors ligne")
        for p in self.pieces:
            yield p


def fake_retrieve(query, settings):
    return [Neighbour(i, i <= 8, i, f"chunk {i}") for i in range(1, 11)]


def run_rag(llm, query=SCAM):
    return collect(query_rag(query, settings=get_settings(), retrieve=fake_retrieve, llm=llm))


def test_events_arrive_in_the_expected_order():
    types = [e["type"] for e in run_rag(FakeLLM())]
    assert types[:2] == ["sources", "verdict"]
    assert types[-2:] == ["metadata", "done"]
    assert set(types[2:-2]) == {"token"}


def test_verdict_is_computed_without_llm():
    verdict = next(e for e in run_rag(FakeLLM()) if e["type"] == "verdict")["data"]
    assert verdict["risk_level"] == "eleve"
    assert {s["code"] for s in verdict["signals"]} >= {"payment_request", "personal_contact"}


def test_sources_are_limited_and_ranked():
    sources = run_rag(FakeLLM())[0]["data"]
    assert [s["rank"] for s in sources] == [1, 2, 3]
    assert "content" not in sources[0] and "excerpt" in sources[0]


def test_llm_failure_still_returns_verdict_and_sources():
    types = [e["type"] for e in run_rag(FakeLLM(fail=True))]
    assert types == ["sources", "verdict", "error", "metadata", "done"]


def test_metadata_reports_invented_citations():
    meta = next(e for e in run_rag(FakeLLM(["Voir [1] et [9]."])) if e["type"] == "metadata")["data"]
    assert meta["invalid_citations"] == [9]
    assert meta["ttft_ms"] is not None


def test_too_short_offer_is_rejected():
    with pytest.raises(ValueError):
        run_rag(FakeLLM(), query="trop court")
