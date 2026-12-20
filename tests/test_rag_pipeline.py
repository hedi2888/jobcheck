"""Tests du pipeline RAG : client LLM, prompt et orchestrateur query_rag (séances 3 et 6).

Aucune base, aucun modèle, aucun LLM réel : les faux objets viennent de tests/conftest.py.
Les tests asynchrones tournent nativement grâce à pytest-asyncio (asyncio_mode = "auto").
"""

from unittest.mock import MagicMock

import pytest

from ai_service.app.config import get_settings
from ai_service.app.services import rag_engine
from ai_service.app.services.llm import LLMClient, LLMError
from ai_service.app.services.prompt import build_messages, invalid_citations
from ai_service.app.services.rag_engine import query_rag
from ai_service.app.services.retrieval import Neighbour
from ai_service.app.services.scoring import detect_signals


async def run_rag(query, retrieve, llm) -> list[dict]:
    return [event async for event in query_rag(query, settings=get_settings(), retrieve=retrieve, llm=llm)]


# ---------- Client LLM (format OpenAI, streaming) ----------


async def test_llm_client_streams_tokens_in_order(sse_transport):
    client = LLMClient("http://fake/v1", "m", transport=sse_transport(["Risque ", "élevé", "."]))
    pieces = [p async for p in client.stream_chat([{"role": "user", "content": "x"}])]
    assert pieces == ["Risque ", "élevé", "."]


async def test_llm_client_raises_on_http_error(sse_transport):
    client = LLMClient("http://fake/v1", "m", transport=sse_transport([], status=500))
    with pytest.raises(LLMError):
        [p async for p in client.stream_chat([{"role": "user", "content": "x"}])]


# ---------- Prompt ----------


def two_neighbours():
    return [Neighbour(1, True, 11, "Pay the training fee to start"), Neighbour(2, False, 22, "Senior engineer")]


def test_prompt_contains_verdict_signals_and_numbered_neighbours(scam_offer):
    messages = build_messages(scam_offer, 0.82, "eleve", detect_signals(scam_offer), two_neighbours())
    user = messages[1]["content"]
    assert "ÉLEVÉ" in user and "0.82" in user
    assert "Demande de paiement" in user
    assert "[1] Offre FRAUDULEUSE" in user and "[2] Offre légitime" in user


def test_prompt_forbids_inventing(scam_offer):
    assert "N'invente aucun fait" in build_messages(scam_offer, 0.1, "faible", [], [])[0]["content"]


def test_invalid_citations_are_detected():
    assert invalid_citations("Comme [1] et [3], voir aussi [7].", n_sources=2) == [3, 7]
    assert invalid_citations("Comme [1].", n_sources=10) == []


# ---------- Orchestrateur query_rag ----------


async def test_events_arrive_in_the_expected_order(scam_offer, fake_retrieve, fake_llm):
    types = [e["type"] for e in await run_rag(scam_offer, fake_retrieve, fake_llm())]
    assert types[:2] == ["sources", "verdict"]
    assert types[-2:] == ["metadata", "done"]
    assert set(types[2:-2]) == {"token"}


async def test_verdict_is_computed_without_llm(scam_offer, fake_retrieve, fake_llm):
    events = await run_rag(scam_offer, fake_retrieve, fake_llm())
    verdict = next(e for e in events if e["type"] == "verdict")["data"]
    assert verdict["risk_level"] == "eleve"
    assert {s["code"] for s in verdict["signals"]} >= {"payment_request", "personal_contact"}


async def test_verdict_is_sent_before_the_llm_is_called(scam_offer, fake_retrieve, fake_llm):
    llm = fake_llm()
    stream = query_rag(scam_offer, settings=get_settings(), retrieve=fake_retrieve, llm=llm)
    assert (await anext(stream))["type"] == "sources"
    assert (await anext(stream))["type"] == "verdict"
    assert llm.calls == 0  # le candidat a déjà son verdict, le LLM n'a pas encore été sollicité
    await stream.aclose()


async def test_sources_are_limited_and_ranked(scam_offer, fake_retrieve, fake_llm):
    sources = (await run_rag(scam_offer, fake_retrieve, fake_llm()))[0]["data"]
    assert [s["rank"] for s in sources] == [1, 2, 3]
    assert "content" not in sources[0] and "excerpt" in sources[0]


async def test_llm_failure_still_returns_verdict_and_sources(scam_offer, fake_retrieve, fake_llm):
    types = [e["type"] for e in await run_rag(scam_offer, fake_retrieve, fake_llm(fail=True))]
    assert types == ["sources", "verdict", "error", "metadata", "done"]


async def test_metadata_reports_invented_citations(scam_offer, fake_retrieve, fake_llm):
    events = await run_rag(scam_offer, fake_retrieve, fake_llm(["Voir [1] et [99]."]))
    meta = next(e for e in events if e["type"] == "metadata")["data"]
    assert meta["invalid_citations"] == [99]
    assert meta["ttft_ms"] is not None and meta["total_ms"] >= meta["retrieval_ms"]


async def test_no_neighbour_still_gives_a_verdict(scam_offer, fake_llm):
    events = await run_rag(scam_offer, lambda q, s: [], fake_llm())
    assert events[0] == {"type": "sources", "data": []}
    assert events[1]["data"]["risk_level"] == "eleve"  # la demande de paiement suffit


async def test_too_short_offer_is_rejected(fake_retrieve, fake_llm):
    with pytest.raises(ValueError):
        await run_rag("trop court", fake_retrieve, fake_llm())


# ---------- Recherche réelle (_retrieve) avec base et modèles simulés ----------


def test_retrieve_opens_the_database_and_uses_the_configured_mode(monkeypatch, neighbours):
    embedder, conn = MagicMock(), MagicMock()
    conn.__enter__.return_value = conn
    monkeypatch.setattr(rag_engine, "_models", lambda *args: (embedder, None))
    monkeypatch.setattr("scripts.db.connect", lambda: conn)
    calls = {}

    def fake_find(conn_arg, embedder_arg, text, strategy, **kwargs):
        calls.update(conn=conn_arg, embedder=embedder_arg, strategy=strategy, **kwargs)
        return neighbours

    monkeypatch.setattr(rag_engine, "find_neighbours", fake_find)
    settings = get_settings()
    assert rag_engine._retrieve("offre", settings) == neighbours
    assert calls["conn"] is conn and calls["embedder"] is embedder
    assert calls["mode"] == settings.rag_mode and calls["strategy"] == settings.chunk_strategy
