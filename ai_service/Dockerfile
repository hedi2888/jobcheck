# syntax=docker/dockerfile:1
# Microservice IA JobCheck (recherche hybride + score + explication) — image multi-stage (séance 7).
# Construite depuis la racine du dépôt : docker build -f ai_service/Dockerfile -t jobcheck-ai .
# Le LLM (Ollama) reste sur la machine hôte : il n'est pas embarqué dans l'image.

# ---------- Étape 1 : dépendances + téléchargement du modèle d'embedding ----------
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 HF_HOME=/opt/hf
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# torch en version CPU : environ 200 Mo au lieu de plus de 2 Go avec les bibliothèques CUDA
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY ai_service/requirements.txt .
RUN pip install -r requirements.txt
# Le modèle est téléchargé une fois, au build : le conteneur démarre sans accès à Internet.
ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBEDDING_MODEL}')"

# ---------- Étape 2 : image finale ----------
FROM python:3.11-slim AS runtime
ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/opt/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
    EMBEDDING_MODEL=${EMBEDDING_MODEL} RAG_MODE=hybrid
RUN useradd --create-home --uid 1000 jobcheck
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder --chown=jobcheck /opt/hf /opt/hf
COPY scripts/__init__.py scripts/db.py scripts/
COPY ai_service ai_service
USER jobcheck
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4)"
CMD ["uvicorn", "ai_service.app.main:app", "--host", "0.0.0.0", "--port", "8001"]
