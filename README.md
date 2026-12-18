# JobCheck — Détection d'offres d'emploi frauduleuses (RAG)

> Projet Fédérateur d'Ingénierie IA & Big Data — Classe BDI IA 3ème TA (temps aménagé)
> Binôme : **Mohamed Hedi Annabi** · **Nermine Zouaoui**

## 1. Vision produit

Un candidat colle une offre d'emploi. JobCheck lui renvoie en quelques secondes :

- un **niveau de risque de fraude** (faible / moyen / élevé) ;
- les **signaux d'alerte** détectés (pas de logo, demande de paiement, salaire irréaliste…) ;
- les **offres frauduleuses déjà connues** qui lui ressemblent le plus, avec une explication courte.

**Problème :** les fausses offres d'emploi visent surtout les jeunes diplômés et les demandeurs d'emploi.
Elles servent à voler de l'argent, une pièce d'identité ou des coordonnées bancaires. Une liste de mots
interdits est facilement contournée, et un classifieur seul donne un score sans preuve.

**Principe :** le verdict est calculé à partir des offres étiquetées les plus proches (retrieval), puis
le LLM **explique** ce verdict en citant les offres retrouvées. Il ne l'invente pas.

## 2. Architecture

```mermaid
flowchart LR
    UI[Interface React] <--> API[API principale<br/>FastAPI]
    API <--> AI[Microservice IA<br/>retrieval + score]
    AI <--> LLM[LLM<br/>explication]
    AI <--> DB[(PostgreSQL 16<br/>+ pgvector)]
    API --> DB
    CSV[CSV Kaggle] --> PREP[scripts/prepare_data.py] --> ING[scripts/ingest.py] --> DB
```

| Couche | Technologie |
| --- | --- |
| Frontend | React (Vite) |
| Backend | FastAPI + Pydantic v2 (API principale + microservice IA) |
| Base de données | PostgreSQL 16 + pgvector (vecteurs, recherche plein texte, historique) |
| Tests / CI | Pytest + Ruff + GitHub Actions |
| Conteneurisation | Docker Compose |

Le choix de la base vectorielle est argumenté dans [`docs/choix_base_vectorielle.md`](docs/choix_base_vectorielle.md).

## 3. Structure du dépôt

```
jobcheck/
├── ai_service/            # Microservice IA (retrieval, score, explication) — S3
├── backend/               # API principale FastAPI — S4
├── frontend/              # Application React — S5
├── scripts/               # Préparation des données et ingestion (CLI)
├── data/
│   ├── raw/               # Corpus brut (échantillon commité, CSV complet ignoré)
│   ├── processed/         # Base de référence / jeu de test (générés)
│   └── eval/              # Jeux d'évaluation (ids de test, golden dataset)
├── docs/                  # Fiche de cadrage, choix techniques, rapports
├── docker/postgres/       # Script d'initialisation de la base
├── tests/                 # Tests Pytest sur les données et les scripts
├── docker-compose.yml
└── .env.example
```

## 4. Démarrage rapide

```bash
# 1. Variables d'environnement
cp .env.example .env            # puis modifier le mot de passe

# 2. Base de données (PostgreSQL 16 + pgvector) et interface web Adminer
docker compose up -d
docker compose ps               # les deux services doivent être "healthy" / "running"

# 3. Environnement Python
python -m venv .venv
source .venv/bin/activate       # Windows : .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt

# 4. Données (voir data/raw/README.md pour le téléchargement Kaggle)
python scripts/prepare_data.py

# 5. Tests et qualité
pytest
ruff check .
```

Adminer (interface web de la base) : http://localhost:8081 — système *PostgreSQL*, serveur `db`.

## 5. Données

Dataset Kaggle [Real or Fake Job Posting Prediction](https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction) :
17 880 offres (2012–2014), dont 866 frauduleuses, 18 colonnes.

- **Échantillon :** les 866 fraudes + 2 600 offres légitimes tirées au hasard (graine 42).
- **Découpage :** 80 % base de référence indexée, 20 % jeu de test jamais indexé, même proportion de fraudes.

## 6. Matrice des responsabilités

R = réalise · A = valide · C = consulté

| Domaine | Hedi | Nermine |
| --- | --- | --- |
| Données, préparation, ingestion | R/A | C |
| Embeddings, retrieval hybride, reranker, score | R/A | C |
| Explication LLM, évaluation (Ragas, métriques) | R/A | C |
| API FastAPI, DTOs, SSE, persistance | C | R/A |
| Frontend React | C | R/A |
| Docker Compose, CI GitHub Actions | R | A |
| Tests Pytest | R (IA, données) | R (API, front) |
| Documentation, README, soutenance | R | R |

Chaque Pull Request est relue et validée par l'autre membre avant fusion dans `main`.

## 7. Conventions Git

- `main` est protégée : on ne pousse jamais directement dessus, tout passe par une Pull Request.
- Une branche par tâche : `feat/ingestion`, `fix/healthcheck`, `docs/readme`, `test/data-split`.
- Messages de commit au format *Conventional Commits* : `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `chore: ...`.

## 8. Feuille de route

| Séance | Objectif | Statut |
| --- | --- | --- |
| S1 | Cadrage, dépôt, données, Docker pgvector | En cours |
| S2 | Ingestion, chunking, indexation, recherche top-k | À faire |
| S3 | Retrieval hybride + RRF, reranker, golden dataset, Ragas | À faire |
| S4 | API FastAPI async, Pydantic v2, SSE, persistance | À faire |
| S5 | Frontend React | À faire |
| S6 | CI/CD, évaluation continue | À faire |
| S7 | Soutenance finale | À faire |
