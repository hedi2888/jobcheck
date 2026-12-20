"""Comparaison des modes de recherche sur les offres du jeu de test (séance 3).

Modes comparés : dense (baseline S2) | sparse (plein texte) | hybrid (RRF) | hybrid_rerank (RRF + Cross-Encoder)

Pour chaque mode et chaque offre de test (jamais indexée) :
  - Précision@10 et Fraude repérée@10 sur les voisines (comme en S2) ;
  - verdict du score de risque (voisines + signaux) : rappel, précision, faux positifs ;
  - latence moyenne de la recherche.

Résultat écrit dans docs/benchmark_retrieval.md.

Usage :
    python -m scripts.benchmark_retrieval            # 100 offres (50 fraudes + 50 légitimes)
    python -m scripts.benchmark_retrieval --n 40
"""

from __future__ import annotations

import argparse
import time
from datetime import date
from pathlib import Path

import pandas as pd

from ai_service.app.config import get_settings
from ai_service.app.services.retrieval import find_neighbours
from ai_service.app.services.scoring import FRAUD_THRESHOLD, detect_signals, risk_score
from scripts.benchmark_chunking import pick_queries
from scripts.db import connect

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "benchmark_retrieval.md"
MODES = ("dense", "sparse", "hybrid", "hybrid_rerank")


def evaluate(conn, embedder, reranker, queries: pd.DataFrame, mode: str, settings) -> dict:
    precisions, fraud_hits, latencies = [], [], []
    tp = fp = fn = tn = 0
    for q in queries.itertuples():
        text = q.document if isinstance(q.document, str) else ""
        label = bool(q.fraudulent)

        start = time.perf_counter()
        neighbours = find_neighbours(
            conn,
            embedder,
            text,
            settings.chunk_strategy,
            mode=mode,
            reranker=reranker,
            candidates=settings.candidates,
            neighbours=settings.neighbours,
            rrf_k=settings.rrf_k,
        )
        latencies.append((time.perf_counter() - start) * 1000)

        labels = [n.fraudulent for n in neighbours]
        if labels:
            precisions.append(sum(f == label for f in labels) / len(labels))
        if label:
            fraud_hits.append(any(labels))

        score, _ = risk_score(labels, detect_signals(text))
        predicted = score >= FRAUD_THRESHOLD
        tp += predicted and label
        fp += predicted and not label
        fn += (not predicted) and label
        tn += (not predicted) and (not label)

    return {
        "Mode": mode,
        "Précision@10": f"{sum(precisions) / max(len(precisions), 1):.2f}",
        "Fraude repérée@10": f"{sum(fraud_hits)}/{len(fraud_hits)}",
        "Rappel (verdict)": f"{tp / max(tp + fn, 1):.2f}",
        "Précision (verdict)": f"{tp / max(tp + fp, 1):.2f}",
        "Faux positifs": f"{fp / max(fp + tn, 1):.0%}",
        "Latence moyenne (ms)": f"{sum(latencies) / len(latencies):.0f}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=100, help="nombre d'offres de test évaluées")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    args = parser.parse_args()

    from sentence_transformers import CrossEncoder, SentenceTransformer

    settings = get_settings()
    embedder = SentenceTransformer(settings.embedding_model)
    reranker = CrossEncoder(settings.reranker_model) if "hybrid_rerank" in args.modes else None
    queries = pick_queries(args.n, args.seed)

    results = []
    with connect() as conn:
        for mode in args.modes:
            print(f"Évaluation du mode {mode}...")
            results.append(evaluate(conn, embedder, reranker, queries, mode, settings))
            conn.rollback()

    table = pd.DataFrame(results)
    print("\n" + table.to_string(index=False))
    REPORT.write_text(
        "# Benchmark de la recherche (séance 3)\n\n"
        f"Date : {date.today().isoformat()} · Découpage : `{settings.chunk_strategy}` · "
        f"Embedding : `{settings.embedding_model}` · Reranker : `{settings.reranker_model}` · "
        f"{len(queries)} offres de test ({(queries['fraudulent'] == 1).sum()} frauduleuses), graine {args.seed}.\n\n"
        + table.to_markdown(index=False, disable_numparse=True)
        + "\n\n- **dense** : baseline de la séance 2 (pgvector seul).\n"
        "- **sparse** : recherche plein texte PostgreSQL (équivalent BM25).\n"
        "- **hybrid** : fusion des deux classements par RRF (k = "
        f"{settings.rrf_k}).\n"
        f"- **hybrid_rerank** : RRF, puis Cross-Encoder sur les {settings.candidates} meilleures offres.\n"
        f"- **Verdict** : score de risque (75 % voisines + 25 % signaux) ≥ {FRAUD_THRESHOLD} → offre suspecte.\n"
        "- Échantillon équilibré (50 % de fraudes) : la précision réelle sera plus basse avec 5 % de fraudes.\n",
        encoding="utf-8",
    )
    print(f"\nRapport écrit dans {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
