# Déploiement avec Docker (séance 7)

Toute l'application démarre avec une seule commande. Seul le LLM reste hors de Docker : Ollama tourne sur la machine hôte.

```bash
docker compose down                                       # arrête la stack de développement (base + Adminer)
docker compose -f docker-compose.prod.yml up -d --build   # construit et lance les 4 conteneurs
```

Ouvrir **http://localhost:3000**. Pour arrêter : `docker compose -f docker-compose.prod.yml down`.
Ne jamais ajouter `-v`, qui supprimerait le volume de la base et donc les offres indexées.

## Architecture des conteneurs

```mermaid
flowchart LR
    U[Navigateur] -->|:3000| W[frontend<br/>Nginx + React]
    W -->|/api, SSE sans tampon| A[backend<br/>FastAPI :8000]
    A -->|SSE| I[ai_service<br/>FastAPI :8001]
    I --> D[(db<br/>PostgreSQL 16 + pgvector)]
    A --> D
    I -->|host.docker.internal:11434| O[Ollama<br/>sur l'hôte]
```

Seul le port 3000 est ouvert vers l'extérieur. La base n'est ouverte que sur `127.0.0.1:5432`, pour l'ingestion et Adminer.
L'API et le microservice IA ne sont joignables qu'à l'intérieur du réseau Docker `backend-net`.

## Les images

| Image | Dockerfile | Étape de build | Image finale |
| --- | --- | --- | --- |
| `jobcheck-api` | `backend/Dockerfile` | dépendances de `requirements-api.txt` dans un environnement virtuel | Python slim, l'API et `scripts/db.py` seulement, utilisateur non root |
| `jobcheck-ai` | `ai_service/Dockerfile` | torch **CPU**, sentence-transformers, téléchargement du modèle d'embedding | Python slim, modèle embarqué, démarrage hors ligne (`HF_HUB_OFFLINE=1`), utilisateur non root |
| `jobcheck-web` | `frontend/Dockerfile` | `npm ci`, puis `npm run build` (TypeScript strict) | Nginx seul, sans Node ni `node_modules` |

Le multi-stage garde les outils de build (pip, npm, caches) hors des images finales.
Le fichier `.env` est exclu par `.dockerignore` : aucun secret n'est copié dans une image. Les variables sont passées par `docker-compose.prod.yml`.

## Variables utiles (facultatives, dans `.env`)

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `APP_PORT` | `3000` | Port de l'interface |
| `LLM_BASE_URL_DOCKER` | `http://host.docker.internal:11434/v1` | Adresse d'Ollama vue depuis le conteneur |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Modèle embarqué dans l'image IA. Il doit être le même que celui de l'ingestion. |

## Contrôle dans la CI

Le job **Images Docker** de GitHub Actions construit les 3 images à chaque PR, démarre toute la stack, attend les healthchecks,
puis vérifie que l'interface répond et que `/api` atteint bien l'API et la base.
