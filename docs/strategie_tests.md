# Stratégie de tests et CI (séance 6)

Toute la suite Python tourne **sans Docker, sans PostgreSQL rempli, sans modèle et sans Ollama**, en environ 2 secondes.
Les dépendances lourdes sont remplacées par des faux objets définis dans les deux `conftest.py`.

## Ce qui est testé

| Fichier | Ce qu'il vérifie | Faux objets utilisés |
| --- | --- | --- |
| `tests/test_data.py` | Nettoyage du texte, découpage base / test sans fuite, proportion de fraudes | — |
| `tests/test_chunking.py` | Taille des fenêtres, chevauchement, aucun token perdu | Faux tokenizer |
| `tests/test_retrieval_scoring.py` | Fusion RRF, reranker, requêtes SQL dense et plein texte, modes de recherche, signaux et score | `fake_conn` (MagicMock psycopg) |
| `tests/test_rag_pipeline.py` | Client LLM en streaming, prompt, ordre des événements, verdict avant le LLM, dégradation gracieuse | `fake_llm`, `fake_retrieve`, `sse_transport` |
| `tests/test_ai_service_api.py` | Microservice IA : format SSE, erreurs, chargement unique des modèles | `monkeypatch` |
| `tests/test_evaluation.py` | Golden dataset, métriques, contrôle qualité de la CI | — |
| `backend/tests/test_api_endpoints.py` | `/health`, validation 422, `/chat/sync`, `/chat/stream` (SSE), `/history`, CORS, Swagger | `FakeAI`, `AsyncMock`, SQLite en mémoire |
| `backend/tests/test_ai_client.py` | Lecture du flux SSE du microservice, erreurs HTTP et réseau | `httpx.MockTransport` |

Les tests `async def` tournent nativement avec **pytest-asyncio** (`asyncio_mode = "auto"` dans `pyproject.toml`).

## Contrôles de la CI GitHub Actions

| Étape | Outil | Bloque la PR si… |
| --- | --- | --- |
| Lint | `ruff check .` | une règle de style ou un bug probable est détecté |
| Format | `ruff format --check .` | un fichier n'est pas formaté |
| Typage | `mypy` | une erreur de type apparaît |
| Tests | `pytest --cov` | un test échoue ou la couverture passe sous **80 %** |
| Qualité du RAG | `python -m scripts.check_quality` | fidélité Ragas < 0,85, rappel < 0,85, précision < 0,70, citation inventée ou échec du LLM |
| Frontend | oxlint, Vitest, `tsc -b` | une erreur de lint, de test ou de type TypeScript |

## Pourquoi la qualité Ragas est contrôlée sur un fichier commité

La CI n'a ni la base remplie ni Ollama : elle ne peut pas relancer l'évaluation, qui prend plusieurs minutes avec un juge `qwen2.5:7b`.
L'évaluation est donc lancée en local (`python -m scripts.evaluate_rag`), son résultat `data/eval/results.json` est commité,
et la CI refuse toute PR dont les résultats commités sont sous les objectifs.

## Couverture

La couverture mesure le microservice IA, l'API principale et les scripts testables. Cinq scripts en ligne de commande sont exclus,
car ils ne font qu'appeler la vraie base ou les vrais modèles : `ingest.py`, `search.py`, `analyze.py`, `benchmark_chunking.py`
et `benchmark_retrieval.py`. Leurs résultats sont publiés dans `docs/benchmark_*.md`.
