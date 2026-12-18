"""Connexion à PostgreSQL + pgvector et création des tables de la séance 2."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5 et all-MiniLM-L6-v2 : 384 dimensions


def load_env(path: Path = ROOT / ".env") -> None:
    """Charge les variables du fichier .env (sans écraser celles déjà définies)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def connect():
    """Ouvre une connexion psycopg avec le type `vector` enregistré."""
    import psycopg
    from pgvector.psycopg import register_vector

    load_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL manquant : copiez .env.example en .env et remplissez-le.")
    conn = psycopg.connect(url, autocommit=False)
    register_vector(conn)
    return conn


SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS job_offers (
    job_id            INTEGER      PRIMARY KEY,
    title             TEXT         NOT NULL,
    document          TEXT         NOT NULL,
    fraudulent        BOOLEAN      NOT NULL,
    split             VARCHAR(5)   NOT NULL CHECK (split IN ('index', 'test')),
    has_company_logo  BOOLEAN      NOT NULL DEFAULT FALSE,
    telecommuting     BOOLEAN      NOT NULL DEFAULT FALSE,
    salary_range      TEXT,
    content_hash      CHAR(64)     NOT NULL,
    ingested_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS offer_chunks (
    chunk_id        BIGSERIAL    PRIMARY KEY,
    job_id          INTEGER      NOT NULL REFERENCES job_offers (job_id) ON DELETE CASCADE,
    chunk_strategy  VARCHAR(20)  NOT NULL,
    chunk_index     SMALLINT     NOT NULL,
    content         TEXT         NOT NULL,
    token_count     SMALLINT     NOT NULL,
    embedding       VECTOR({EMBEDDING_DIM}) NOT NULL,
    content_tsv     TSVECTOR     GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    UNIQUE (job_id, chunk_strategy, chunk_index)
);

-- Un index HNSW PAR stratégie : un index unique renverrait les chunks les plus proches toutes
-- stratégies confondues, puis le filtre chunk_strategy les éliminerait (post-filtrage).
DROP INDEX IF EXISTS idx_offer_chunks_embedding;
CREATE INDEX IF NOT EXISTS idx_offer_chunks_embedding_256
    ON offer_chunks USING hnsw (embedding vector_cosine_ops) WHERE chunk_strategy = 'tokens_256';
CREATE INDEX IF NOT EXISTS idx_offer_chunks_embedding_512
    ON offer_chunks USING hnsw (embedding vector_cosine_ops) WHERE chunk_strategy = 'tokens_512';
CREATE INDEX IF NOT EXISTS idx_offer_chunks_tsv ON offer_chunks USING gin (content_tsv);
CREATE INDEX IF NOT EXISTS idx_offer_chunks_strategy ON offer_chunks (chunk_strategy);
"""


def create_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(SCHEMA_SQL)
    conn.commit()
