"""Recherche top-k des offres les plus proches (démo de l'audit de la séance 2).

Usage :
    python -m scripts.search "Work from home, earn $5000 a week, no experience needed"
    python -m scripts.search "Senior Python developer, Berlin office" --k 5 --strategy tokens_512
"""

from __future__ import annotations

import argparse
import os
import time

from scripts.chunking import STRATEGIES
from scripts.db import connect, load_env
from scripts.ingest import DEFAULT_MODEL

SEARCH_SQL = """
SELECT c.job_id, o.title, o.fraudulent, c.chunk_index,
       1 - (c.embedding <=> %(vec)s) AS similarity,
       left(c.content, 160) AS extract
FROM offer_chunks c
JOIN job_offers o USING (job_id)
WHERE c.chunk_strategy = %(strategy)s
  AND o.split = 'index'
ORDER BY c.embedding <=> %(vec)s
LIMIT %(k)s
"""


def search(conn, model, query: str, k: int, strategy: str) -> list[tuple]:
    vec = model.encode(query, normalize_embeddings=True)
    with conn.cursor() as cur:
        cur.execute(SEARCH_SQL, {"vec": vec, "strategy": strategy, "k": k})
        return cur.fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", help="texte de l'offre (ou une partie)")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--strategy", choices=list(STRATEGIES), default="tokens_256")
    args = parser.parse_args()

    from sentence_transformers import SentenceTransformer

    load_env()
    model = SentenceTransformer(os.environ.get("EMBEDDING_MODEL") or DEFAULT_MODEL)
    with connect() as conn:
        start = time.perf_counter()
        rows = search(conn, model, args.query, args.k, args.strategy)
        elapsed = (time.perf_counter() - start) * 1000

    print(f"\nTop-{args.k} ({args.strategy}) en {elapsed:.0f} ms\n")
    for rank, (job_id, title, fraudulent, chunk_index, similarity, extract) in enumerate(rows, start=1):
        label = "FRAUDE " if fraudulent else "légitime"
        print(f"[{rank}] {similarity:.3f}  {label}  offre {job_id} (chunk {chunk_index}) — {title}")
        print(f"     {extract}...\n")


if __name__ == "__main__":
    main()
