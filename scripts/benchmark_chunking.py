"""Comparaison des stratégies de découpage sur 10 offres du jeu de test (séance 2).

Pour chaque offre de test (jamais indexée), on cherche les offres les plus proches
dans la base, pour chaque stratégie de découpage, et on mesure :
  - précision@10 : part des 10 offres voisines qui ont la MÊME étiquette que l'offre de test ;
  - fraude repérée@10 : pour une offre frauduleuse, au moins une fraude parmi ses 10 voisines ;
  - latence moyenne de la recherche (ms) et nombre de chunks indexés.

Le résultat est écrit dans docs/benchmark_chunking.md.

Usage :
    python -m scripts.benchmark_chunking            # 10 offres (5 fraudes + 5 légitimes)
    python -m scripts.benchmark_chunking --n 40
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import date
from pathlib import Path

import pandas as pd

from scripts.chunking import STRATEGIES
from scripts.db import connect, load_env
from scripts.ingest import DEFAULT_MODEL

ROOT = Path(__file__).resolve().parents[1]
TEST_CSV = ROOT / "data" / "processed" / "offers_test.csv"
REPORT = ROOT / "docs" / "benchmark_chunking.md"
K_OFFERS = 10
K_CHUNKS = 50  # on remonte plus de chunks que d'offres, car une offre peut avoir plusieurs chunks

NEIGHBOURS_SQL = """
SELECT c.job_id, o.fraudulent, 1 - (c.embedding <=> %(vec)s) AS similarity
FROM offer_chunks c
JOIN job_offers o USING (job_id)
WHERE c.chunk_strategy = %(strategy)s AND o.split = 'index'
ORDER BY c.embedding <=> %(vec)s
LIMIT %(k)s
"""


def pick_queries(n: int, seed: int) -> pd.DataFrame:
    test = pd.read_csv(TEST_CSV)
    half = n // 2
    fraud = test[test["fraudulent"] == 1].sample(n=half, random_state=seed)
    legit = test[test["fraudulent"] == 0].sample(n=n - half, random_state=seed)
    return pd.concat([fraud, legit]).reset_index(drop=True)


def top_offers(rows: list[tuple], k: int) -> list[tuple[int, bool]]:
    """Garde la première occurrence de chaque offre (son meilleur chunk), jusqu'à k offres."""
    seen: dict[int, bool] = {}
    for job_id, fraudulent, _ in rows:
        if job_id not in seen:
            seen[job_id] = fraudulent
        if len(seen) == k:
            break
    return list(seen.items())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=10, help="nombre d'offres de test évaluées")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    from sentence_transformers import SentenceTransformer

    load_env()
    model_name = os.environ.get("EMBEDDING_MODEL") or DEFAULT_MODEL
    model = SentenceTransformer(model_name)
    queries = pick_queries(args.n, args.seed)
    vectors = model.encode(queries["document"].fillna("").tolist(), normalize_embeddings=True)

    results = []
    with connect() as conn, conn.cursor() as cur:
        for strategy in STRATEGIES:
            cur.execute("SELECT count(*) FROM offer_chunks WHERE chunk_strategy = %s", (strategy,))
            n_chunks = cur.fetchone()[0]
            if n_chunks == 0:
                print(f"[{strategy}] aucun chunk : lancez d'abord python -m scripts.ingest")
                continue
            precisions, fraud_hits, latencies = [], [], []
            for query, vec in zip(queries.itertuples(), vectors, strict=True):
                start = time.perf_counter()
                cur.execute(NEIGHBOURS_SQL, {"vec": vec, "strategy": strategy, "k": K_CHUNKS})
                rows = cur.fetchall()
                latencies.append((time.perf_counter() - start) * 1000)
                neighbours = top_offers(rows, K_OFFERS)
                label = bool(query.fraudulent)
                precisions.append(sum(f == label for _, f in neighbours) / len(neighbours))
                if label:
                    fraud_hits.append(any(f for _, f in neighbours))
            results.append(
                {
                    "Stratégie": strategy,
                    "Taille / chevauchement (tokens)": "{} / {}".format(*STRATEGIES[strategy]),
                    "Chunks indexés": n_chunks,
                    "Précision@10": f"{sum(precisions) / len(precisions):.2f}",
                    "Fraude repérée@10": f"{sum(fraud_hits)}/{len(fraud_hits)}",
                    "Latence moyenne (ms)": f"{sum(latencies) / len(latencies):.1f}",
                }
            )

    table = pd.DataFrame(results)
    print("\n" + table.to_string(index=False))

    REPORT.write_text(
        "# Benchmark du découpage (séance 2)\n\n"
        f"Date : {date.today().isoformat()} · Modèle : `{model_name}` · "
        f"{len(queries)} offres de test ({(queries['fraudulent'] == 1).sum()} frauduleuses), graine {args.seed}.\n\n"
        + table.to_markdown(index=False, disable_numparse=True)
        + "\n\n- **Précision@10** : part des 10 offres voisines ayant la même étiquette que l'offre de test.\n"
        "- **Fraude repérée@10** : offres frauduleuses ayant au moins une fraude parmi leurs 10 voisines.\n"
        "- Les offres de test ne sont jamais indexées : aucune ne peut se retrouver elle-même.\n",
        encoding="utf-8",
    )
    print(f"\nRapport écrit dans {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
