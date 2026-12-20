"""Recherche des offres voisines : voie dense, voie lexicale, fusion RRF et reranking (séance 3).

Pipeline :
    offre collée -> [dense : pgvector]  \
                                         -> fusion RRF -> top 20 -> reranker Cross-Encoder -> top 10 voisines
                 -> [lexical : plein texte PostgreSQL, équivalent BM25] /

Toutes les recherches portent sur les offres de la BASE (split = 'index'), jamais sur le jeu de test.
"""

from __future__ import annotations

from dataclasses import dataclass

DENSE_SQL = """
SELECT c.chunk_id, c.job_id, o.fraudulent, c.content, 1 - (c.embedding <=> %(vec)s) AS score
FROM offer_chunks c
JOIN job_offers o USING (job_id)
WHERE c.chunk_strategy = %(strategy)s AND o.split = 'index'
ORDER BY c.embedding <=> %(vec)s
LIMIT %(k)s
"""

# Une offre entière reliée par ET (&) ne trouverait rien : on relie ses mots par OU (|).
# Chaque mot (racinisé, sans mots vides) n'apparaît qu'une fois dans la requête, pour rester rapide.
SPARSE_SQL = """
WITH q AS (
    SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query
    FROM unnest(tsvector_to_array(to_tsvector('english', %(text)s))) AS lexeme
)
SELECT c.chunk_id, c.job_id, o.fraudulent, c.content, ts_rank(c.content_tsv, q.query) AS score
FROM offer_chunks c
JOIN job_offers o USING (job_id), q
WHERE c.chunk_strategy = %(strategy)s AND o.split = 'index' AND c.content_tsv @@ q.query
ORDER BY score DESC
LIMIT %(k)s
"""

MAX_QUERY_CHARS = 3000
CHUNKS_PER_VOICE = 100


@dataclass
class Neighbour:
    """Une offre de la base retrouvée pour une offre analysée."""

    job_id: int
    fraudulent: bool
    chunk_id: int
    content: str  # meilleur chunk de l'offre (celui qui sera cité)
    dense_rank: int | None = None
    sparse_rank: int | None = None
    dense_score: float | None = None
    sparse_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None


def _best_chunk_per_offer(rows: list[tuple]) -> list[tuple]:
    """Les lignes arrivent triées par pertinence : on garde le premier chunk de chaque offre."""
    seen: set[int] = set()
    offers = []
    for row in rows:
        job_id = row[1]
        if job_id not in seen:
            seen.add(job_id)
            offers.append(row)
    return offers


def dense_search(conn, embedder, text: str, strategy: str, k: int = CHUNKS_PER_VOICE) -> list[tuple]:
    """Voie dense : similarité cosinus entre l'offre et les chunks (index HNSW)."""
    vec = embedder.encode(text[:MAX_QUERY_CHARS], normalize_embeddings=True)
    with conn.cursor() as cur:
        cur.execute(f"SET LOCAL hnsw.ef_search = {int(max(k, 40))}")
        cur.execute(DENSE_SQL, {"vec": vec, "strategy": strategy, "k": k})
        return _best_chunk_per_offer(cur.fetchall())


def sparse_search(conn, text: str, strategy: str, k: int = CHUNKS_PER_VOICE) -> list[tuple]:
    """Voie lexicale : recherche plein texte PostgreSQL (mots communs, pondérés par ts_rank_cd)."""
    with conn.cursor() as cur:
        cur.execute(SPARSE_SQL, {"text": text[:MAX_QUERY_CHARS], "strategy": strategy, "k": k})
        return _best_chunk_per_offer(cur.fetchall())


def rrf_fuse(dense: list[tuple], sparse: list[tuple], k: int = 60) -> list[Neighbour]:
    """Reciprocal Rank Fusion : score(offre) = somme sur les voies de 1 / (k + rang).

    Une offre bien classée dans les deux voies passe devant une offre classée dans une seule.
    """
    fused: dict[int, Neighbour] = {}
    for voice, rows in (("dense", dense), ("sparse", sparse)):
        for rank, (chunk_id, job_id, fraudulent, content, score) in enumerate(rows, start=1):
            n = fused.get(job_id)
            if n is None:
                n = fused[job_id] = Neighbour(job_id, bool(fraudulent), chunk_id, content)
            setattr(n, f"{voice}_rank", rank)
            setattr(n, f"{voice}_score", float(score))
            n.rrf_score += 1.0 / (k + rank)
    return sorted(fused.values(), key=lambda n: n.rrf_score, reverse=True)


def rerank(reranker, text: str, candidates: list[Neighbour]) -> list[Neighbour]:
    """Cross-Encoder : relit chaque paire (offre analysée, chunk candidat) et la note."""
    if not candidates:
        return []
    scores = reranker.predict([(text[:MAX_QUERY_CHARS], n.content) for n in candidates])
    for n, s in zip(candidates, scores, strict=True):
        n.rerank_score = float(s)
    return sorted(
        candidates, key=lambda n: n.rerank_score if n.rerank_score is not None else float("-inf"), reverse=True
    )


def find_neighbours(
    conn,
    embedder,
    text: str,
    strategy: str,
    mode: str = "hybrid_rerank",
    reranker=None,
    candidates: int = 20,
    neighbours: int = 10,
    rrf_k: int = 60,
) -> list[Neighbour]:
    """Retourne les offres voisines selon le mode : dense | sparse | hybrid | hybrid_rerank."""
    if mode == "dense":
        return rrf_fuse(dense_search(conn, embedder, text, strategy), [], rrf_k)[:neighbours]
    if mode == "sparse":
        return rrf_fuse([], sparse_search(conn, text, strategy), rrf_k)[:neighbours]

    fused = rrf_fuse(dense_search(conn, embedder, text, strategy), sparse_search(conn, text, strategy), rrf_k)
    if mode == "hybrid":
        return fused[:neighbours]
    if mode == "hybrid_rerank":
        if reranker is None:
            raise ValueError("le mode hybrid_rerank demande un reranker")
        return rerank(reranker, text, fused[:candidates])[:neighbours]
    raise ValueError(f"mode inconnu : {mode}")
