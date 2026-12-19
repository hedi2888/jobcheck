"""Tests unitaires de la fusion RRF, du reranking et du score de risque (sans base ni modèle)."""

import pytest

from ai_service.app.services.retrieval import Neighbour, rerank, rrf_fuse
from ai_service.app.services.scoring import (
    detect_signals,
    neighbour_fraud_share,
    risk_level,
    risk_score,
)


def row(chunk_id, job_id, fraudulent=False, score=1.0):
    return (chunk_id, job_id, fraudulent, f"chunk {chunk_id}", score)


# ---------- Fusion RRF ----------

def test_rrf_offer_found_by_both_voices_comes_first():
    dense = [row(1, 10), row(2, 20), row(3, 30)]
    sparse = [row(4, 30), row(5, 40)]
    fused = rrf_fuse(dense, sparse, k=60)
    assert fused[0].job_id == 30  # 3e en dense + 1re en lexical > 1re en dense seule


def test_rrf_score_formula():
    fused = rrf_fuse([row(1, 10)], [row(2, 10)], k=60)
    assert fused[0].rrf_score == pytest.approx(2 / 61)
    assert (fused[0].dense_rank, fused[0].sparse_rank) == (1, 1)


def test_rrf_keeps_each_offer_once():
    fused = rrf_fuse([row(1, 10), row(2, 20)], [row(3, 20), row(4, 10)], k=60)
    assert sorted(n.job_id for n in fused) == [10, 20]


def test_rrf_with_one_empty_voice_keeps_order():
    fused = rrf_fuse([row(1, 10), row(2, 20)], [], k=60)
    assert [n.job_id for n in fused] == [10, 20]


def test_rrf_cites_the_dense_chunk_when_both_voices_find_the_offer():
    fused = rrf_fuse([row(1, 10)], [row(9, 10)], k=60)
    assert fused[0].chunk_id == 1


# ---------- Reranking ----------

class FakeReranker:
    def predict(self, pairs):
        return [len(chunk) for _, chunk in pairs]  # le chunk le plus long gagne


def test_rerank_orders_by_cross_encoder_score():
    candidates = [Neighbour(1, False, 1, "court"), Neighbour(2, True, 2, "beaucoup plus long")]
    ranked = rerank(FakeReranker(), "offre", candidates)
    assert [n.job_id for n in ranked] == [2, 1]
    assert ranked[0].rerank_score == len("beaucoup plus long")


def test_rerank_empty_list():
    assert rerank(FakeReranker(), "offre", []) == []


# ---------- Signaux d'alerte ----------

def codes(text):
    return {s.code for s in detect_signals(text)}


def test_payment_request_is_detected():
    assert "payment_request" in codes("You must pay a small registration fee to start.")


def test_salary_mention_is_not_a_payment_request():
    assert "payment_request" not in codes("Competitive pay and benefits for our engineers.")


def test_personal_contact_is_detected():
    assert "personal_contact" in codes("Send your CV on WhatsApp or to jobs.hr@gmail.com")


def test_easy_money_is_detected():
    assert "easy_money" in codes("Work from home and earn $5000 a week, no experience needed")


def test_short_offer_is_detected():
    assert "short_offer" in codes("Data entry job, apply today.")


def test_detailed_legit_offer_has_no_signal():
    text = " ".join(["We are looking for a senior backend engineer to join our Berlin office."] * 10)
    assert codes(text) == set()


def test_signal_keeps_evidence():
    signal = next(s for s in detect_signals("Please pay a processing fee first") if s.code == "payment_request")
    assert signal.evidence.lower() == "pay a processing fee"


# ---------- Score de risque ----------

def test_fraud_share_weights_first_neighbours_more():
    assert neighbour_fraud_share([True, False]) > neighbour_fraud_share([False, True])


def test_fraud_share_bounds():
    assert neighbour_fraud_share([]) == 0.0
    assert neighbour_fraud_share([True] * 10) == pytest.approx(1.0)
    assert neighbour_fraud_share([False] * 10) == 0.0


def test_all_fraud_neighbours_and_signals_give_high_risk():
    score, level = risk_score([True] * 10, detect_signals("pay a registration fee on whatsapp, earn $500 daily"))
    assert score == 1.0 and level == "eleve"


def test_legit_neighbours_without_signal_give_low_risk():
    text = " ".join(["Senior engineer position in our office with a detailed description."] * 10)
    score, level = risk_score([False] * 10, detect_signals(text))
    assert score == 0.0 and level == "faible"


def test_same_input_gives_same_score():
    labels, signals = [True, False, True], detect_signals("work from home")
    assert risk_score(labels, signals) == risk_score(labels, signals)


@pytest.mark.parametrize(("score", "level"), [(0.0, "faible"), (0.34, "faible"), (0.35, "moyen"), (0.6, "eleve")])
def test_risk_levels(score, level):
    assert risk_level(score) == level


def test_payment_request_forces_high_risk_even_with_legit_neighbours():
    signals = detect_signals("Payez 50 dinars de frais de dossier pour réserver votre place.")
    score, level = risk_score([False] * 10, signals)
    assert score == 0.60 and level == "eleve"


def test_other_signals_do_not_force_high_risk():
    text = " ".join(["Work from home with a detailed job description for our support team."] * 10)
    score, level = risk_score([False] * 10, detect_signals(text))
    assert level == "faible"
