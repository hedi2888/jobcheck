# Benchmark de la recherche (séance 3)

Date : 2026-12-18 · Découpage : `tokens_256` · Embedding : `BAAI/bge-small-en-v1.5` · Reranker : `cross-encoder/ms-marco-MiniLM-L-6-v2` · 100 offres de test (50 frauduleuses), graine 42.

| Mode          | Précision@10   | Fraude repérée@10   | Rappel (verdict)   | Précision (verdict)   | Faux positifs   | Latence moyenne (ms)   |
|:--------------|:---------------|:--------------------|:-------------------|:----------------------|:----------------|:-----------------------|
| dense         | 0.84           | 47/50               | 0.90               | 0.98                  | 2%              | 109                    |
| sparse        | 0.81           | 50/50               | 0.78               | 0.95                  | 4%              | 186                    |
| hybrid        | 0.84           | 48/50               | 0.88               | 0.98                  | 2%              | 328                    |
| hybrid_rerank | 0.84           | 46/50               | 0.86               | 0.96                  | 4%              | 1874                   |

- **dense** : baseline de la séance 2 (pgvector seul).
- **sparse** : recherche plein texte PostgreSQL (équivalent BM25).
- **hybrid** : fusion des deux classements par RRF (k = 60).
- **hybrid_rerank** : RRF, puis Cross-Encoder sur les 20 meilleures offres.
- **Verdict** : score de risque (75 % voisines + 25 % signaux) ≥ 0.5 → offre suspecte.
- Échantillon équilibré (50 % de fraudes) : la précision réelle sera plus basse avec 5 % de fraudes.
