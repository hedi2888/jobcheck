"""Tests du golden dataset, des métriques d'évaluation et du contrôle qualité (sans base, modèle ni LLM)."""

import json

import pandas as pd
import pytest

from ai_service.app.services.scoring import detect_signals
from scripts.build_golden_dataset import HANDCRAFTED, sample_test_offers
from scripts.check_quality import check, main
from scripts.evaluate_rag import summarise


def test_handcrafted_cases_cover_both_labels():
    assert {c["expected_fraud"] for c in HANDCRAFTED} == {True, False}
    assert len({c["id"] for c in HANDCRAFTED}) == len(HANDCRAFTED)


def test_french_scam_triggers_payment_and_whatsapp_signals():
    french = next(c for c in HANDCRAFTED if c["id"] == "manuel-01")
    codes = {s.code for s in detect_signals(french["text"])}
    assert {"payment_request", "personal_contact", "urgency"} <= codes


def test_sample_is_balanced_and_reproducible():
    test = pd.DataFrame(
        {
            "job_id": range(40),
            "fraudulent": [1] * 10 + [0] * 30,
            "document": [f"offre {i}" for i in range(40)],
        }
    )
    a, b = sample_test_offers(test, 6, seed=7), sample_test_offers(test, 6, seed=7)
    assert [c["id"] for c in a] == [c["id"] for c in b]
    assert sum(c["expected_fraud"] for c in a) == 6 and len(a) == 12


def result(expected, predicted, faithfulness=None, ttft=100, citations=(), error=None):
    return {
        "expected_fraud": expected,
        "predicted_fraud": predicted,
        "correct": expected == predicted,
        "faithfulness": faithfulness,
        "ttft_ms": ttft,
        "invalid_citations": list(citations),
        "llm_error": error,
    }


def test_summary_metrics():
    results = [result(True, True, 1.0), result(True, False, 0.5), result(False, True, None), result(False, False, 0.9)]
    s = summarise(results)
    assert s["accuracy"] == 0.5
    assert s["recall"] == 0.5 and s["precision"] == 0.5
    assert s["faithfulness"] == pytest.approx(0.8) and s["faithfulness_scored"] == 3


def test_summary_counts_invented_citations_and_llm_errors():
    s = summarise([result(True, True, citations=[7]), result(False, False, error="hors ligne")])
    assert s["invalid_citations"] == 1 and s["llm_errors"] == 1


# ---------- Contrôle qualité de la CI (scripts/check_quality.py) ----------


def good_summary(**changes):
    summary = {
        "cases": 15,
        "faithfulness": 0.893,
        "recall": 0.875,
        "precision": 0.875,
        "invalid_citations": 0,
        "llm_errors": 0,
    }
    return {**summary, **changes}


def test_quality_gate_accepts_current_results():
    assert check(good_summary()) == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"faithfulness": 0.80}, "Fidélité Ragas"),
        ({"faithfulness": None}, "non mesurée"),
        ({"recall": 0.5}, "Rappel"),
        ({"invalid_citations": 2}, "citation inventée"),
        ({"cases": 3}, "Trop peu de cas"),
    ],
)
def test_quality_gate_rejects_regressions(changes, expected):
    failures = check(good_summary(**changes))
    assert len(failures) == 1 and expected in failures[0]


def test_quality_gate_command_fails_on_bad_file(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "results.json"
    bad.write_text(json.dumps({"summary": good_summary(faithfulness=0.4)}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["check_quality", "--results", str(bad)])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 1 and "Qualité insuffisante" in capsys.readouterr().out
