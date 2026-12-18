"""Ingestion des offres dans PostgreSQL + pgvector (séance 2).

Étapes :
  1. lit data/processed/offers_index.csv et offers_test.csv (créés par prepare_data.py) ;
  2. insère toutes les offres dans `job_offers` (avec leur split index / test) ;
  3. découpe les offres de la BASE uniquement (jamais le jeu de test) selon chaque stratégie ;
  4. calcule les embeddings et insère les chunks dans `offer_chunks`.

Usage :
    python -m scripts.ingest                         # les deux stratégies
    python -m scripts.ingest --strategy tokens_256   # une seule
    python -m scripts.ingest --reset                 # vide les tables avant
    python -m scripts.ingest --schema-only           # met à jour tables et index, sans réingérer
"""

from __future__ import annotations

import argparse
import hashlib
import os
import time
from pathlib import Path

import pandas as pd

from scripts.chunking import STRATEGIES, chunk_text
from scripts.db import EMBEDDING_DIM, connect, create_schema, load_env

ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "processed"
DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_offers() -> pd.DataFrame:
    parts = []
    for split, name in (("index", "offers_index.csv"), ("test", "offers_test.csv")):
        path = PROCESSED_DIR / name
        if not path.exists():
            raise SystemExit(f"{path} introuvable : lancez d'abord python scripts/prepare_data.py")
        df = pd.read_csv(path)
        df["split"] = split
        parts.append(df)
    offers = pd.concat(parts, ignore_index=True)
    offers["document"] = offers["document"].fillna("")
    return offers[offers["document"].str.len() > 0]


def insert_offers(conn, offers: pd.DataFrame) -> None:
    rows = [
        (
            int(r.job_id),
            str(r.title) if pd.notna(r.title) else "",
            r.document,
            bool(r.fraudulent),
            r.split,
            bool(r.has_company_logo),
            bool(r.telecommuting),
            r.salary_range if pd.notna(r.salary_range) else None,
            sha256(r.document),
        )
        for r in offers.itertuples()
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO job_offers (job_id, title, document, fraudulent, split,
                                    has_company_logo, telecommuting, salary_range, content_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (job_id) DO NOTHING
            """,
            rows,
        )
    conn.commit()


def ingest_strategy(conn, model, offers: pd.DataFrame, strategy: str, batch_size: int) -> None:
    max_tokens, overlap = STRATEGIES[strategy]
    index_offers = offers[offers["split"] == "index"]

    chunks = []
    for r in index_offers.itertuples():
        for c in chunk_text(r.document, model.tokenizer, max_tokens, overlap):
            chunks.append((int(r.job_id), c))
    print(f"[{strategy}] {len(index_offers)} offres -> {len(chunks)} chunks")

    start = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM offer_chunks WHERE chunk_strategy = %s", (strategy,))
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            vectors = model.encode([c.content for _, c in batch], normalize_embeddings=True, batch_size=batch_size)
            cur.executemany(
                """
                INSERT INTO offer_chunks (job_id, chunk_strategy, chunk_index, content, token_count, embedding)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    (job_id, strategy, c.index, c.content, c.token_count, vec)
                    for (job_id, c), vec in zip(batch, vectors, strict=True)
                ],
            )
            print(f"  {min(i + batch_size, len(chunks))}/{len(chunks)} chunks indexés", end="\r")
    conn.commit()
    print(f"\n[{strategy}] terminé en {time.perf_counter() - start:.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--strategy", choices=list(STRATEGIES), help="une seule stratégie (défaut : toutes)")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--reset", action="store_true", help="vide job_offers et offer_chunks avant l'ingestion")
    parser.add_argument("--schema-only", action="store_true", help="met à jour tables et index, sans réingérer")
    args = parser.parse_args()

    if args.schema_only:
        with connect() as conn:
            create_schema(conn)
        print("Schéma et index mis à jour (aucune donnée modifiée).")
        return

    from sentence_transformers import SentenceTransformer

    load_env()
    model_name = os.environ.get("EMBEDDING_MODEL") or DEFAULT_MODEL
    print(f"Chargement du modèle d'embedding : {model_name}")
    model = SentenceTransformer(model_name)
    get_dim = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
    dim = get_dim()
    if dim != EMBEDDING_DIM:
        raise SystemExit(f"Le modèle produit {dim} dimensions, la table en attend {EMBEDDING_DIM}.")

    offers = load_offers()
    with connect() as conn:
        create_schema(conn)
        if args.reset:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE offer_chunks, job_offers")
            conn.commit()
        insert_offers(conn, offers)
        print(f"{len(offers)} offres dans job_offers ({(offers['split'] == 'test').sum()} de test, non indexées)")
        for strategy in [args.strategy] if args.strategy else list(STRATEGIES):
            ingest_strategy(conn, model, offers, strategy, args.batch_size)


if __name__ == "__main__":
    main()
