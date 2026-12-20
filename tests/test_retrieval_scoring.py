"""Tests unitaires de la fusion RRF, du reranking et du score de risque (sans base ni modèle)."""

from unittest.mock import MagicMock

import pytest

from ai_service.app.services.retrieval import (
    MAX_QUERY_CHARS,
    Neighbour,
    dense_search,
    find_neighbours,
    rerank,
    rrf_fuse,
    sparse_search,
)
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


# ---------- Requêtes SQL et modes de recherche (base simulée) ----------


def fake_embedder():
    embedder = MagicMock()
    embedder.encode.return_value = [0.1, 0.2]
    return embedder


def test_dense_search_keeps_the_best_chunk_of_each_offer(fake_conn):
    conn = fake_conn([row(1, 100), row(2, 100), row(3, 200)])
    offers = dense_search(conn, fake_embedder(), "offre", "tokens_256", k=50)
    assert [r[1] for r in offers] == [100, 200]
    sql, params = conn.cursor_mock.execute.call_args_list[-1].args
    assert "embedding <=>" in sql and "split = 'index'" in sql
    assert params["strategy"] == "tokens_256" and params["k"] == 50


def test_dense_search_raises_hnsw_ef_search_to_k(fake_conn):
    conn = fake_conn()
    dense_search(conn, fake_embedder(), "offre", "tokens_256", k=100)
    assert conn.cursor_mock.execute.call_args_list[0].args[0] == "SET LOCAL hnsw.ef_search = 100"


def test_long_offers_are_truncated_before_embedding(fake_conn):
    embedder = fake_embedder()
    dense_search(fake_conn(), embedder, "x" * (MAX_QUERY_CHARS + 500), "tokens_256")
    assert len(embedder.encode.call_args.args[0]) == MAX_QUERY_CHARS


def test_sparse_search_uses_full_text_or_query(fake_conn):
    conn = fake_conn([row(7, 300), row(8, 300)])
    assert [r[1] for r in sparse_search(conn, "registration fee", "tokens_256")] == [300]
    sql, params = conn.cursor_mock.execute.call_args.args
    assert "' | '" in sql and "ts_rank" in sql and "@@" in sql
    assert params["text"] == "registration fee"


@pytest.mark.parametrize("mode", ["dense", "sparse", "hybrid"])
def test_find_neighbours_modes_return_at_most_n_offers(fake_conn, mode):
    rows = [row(i, i, fraudulent=i % 2 == 0) for i in range(1, 16)]
    result = find_neighbours(fake_conn(rows), fake_embedder(), "offre", "tokens_256", mode=mode, neighbours=10)
    assert len(result) == 10 and all(isinstance(n, Neighbour) for n in result)


def test_find_neighbours_hybrid_rerank_uses_the_cross_encoder(fake_conn):
    rows = [row(i, i) for i in range(1, 6)]
    reranker = MagicMock()
    reranker.predict.side_effect = lambda pairs: [float(i) for i in range(len(pairs))]  # le dernier gagne
    result = find_neighbours(
        fake_conn(rows),
        fake_embedder(),
        "offre",
        "tokens_256",
        mode="hybrid_rerank",
        reranker=reranker,
        candidates=5,
        neighbours=3,
    )
    assert len(result) == 3 and result[0].rerank_score == 4.0


def test_find_neighbours_rejects_rerank_without_model_and_unknown_mode(fake_conn):
    with pytest.raises(ValueError, match="reranker"):
        find_neighbours(fake_conn(), fake_embedder(), "offre", "tokens_256", mode="hybrid_rerank")
    with pytest.raises(ValueError, match="mode inconnu"):
        find_neighbours(fake_conn(), fake_embedder(), "offre", "tokens_256", mode="magique")
