# syntax=docker/dockerfile:1
# API principale JobCheck — image multi-stage (séance 7).
# Construite depuis la racine du dépôt : docker build -f backend/Dockerfile -t jobcheck-api .

# ---------- Étape 1 : installation des dépendances dans un environnement virtuel ----------
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# ---------- Étape 2 : image finale, sans pip ni cache, utilisateur non root ----------
FROM python:3.11-slim AS runtime
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 1000 jobcheck
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
# Seul le code nécessaire : l'API et le lecteur de .env partagé (scripts/db.py)
COPY scripts/__init__.py scripts/db.py scripts/
COPY backend/__init__.py backend/
COPY backend/app backend/app
USER jobcheck
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
