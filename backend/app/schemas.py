"""DTOs Pydantic v2 : le contrat de l'API, visible dans Swagger (/docs)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MIN_OFFER_CHARS = 30
MAX_OFFER_CHARS = 20_000


class AnalyzeRequest(BaseModel):
    offer_text: str = Field(
        min_length=MIN_OFFER_CHARS,
        max_length=MAX_OFFER_CHARS,
        description="Texte complet de l'offre d'emploi, collé par le candidat",
    )
    session_id: uuid.UUID | None = Field(None, description="Identifiant de la session du navigateur (historique)")

    @field_validator("offer_text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if len(value.strip()) < MIN_OFFER_CHARS:
            raise ValueError(f"l'offre doit contenir au moins {MIN_OFFER_CHARS} caractères utiles")
        return value.strip()

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "offer_text": "Work from home and earn 5000 dollars a week. Pay a small registration fee on WhatsApp.",
            }
        }
    )


class SignalDTO(BaseModel):
    code: str
    label: str
    weight: float
    evidence: str


class SourceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rank: int
    job_id: int
    fraudulent: bool
    excerpt: str
    dense_score: float | None = None
    sparse_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None


RiskLevel = Literal["faible", "moyen", "eleve"]


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    risk_score: float | None
    risk_level: RiskLevel | None
    signals: list[SignalDTO]
    explanation: str
    sources: list[SourceDTO]
    status: Literal["completed", "aborted", "error"]
    error: str | None = None
    ttft_ms: int | None = None
    total_ms: int | None = None
    created_at: datetime | None = None


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    excerpt: str
    risk_score: float | None
    risk_level: RiskLevel | None
    status: str
    created_at: datetime


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    ai_service: bool
    models_loaded: bool | None = None


class ErrorResponse(BaseModel):
    error: str
    detail: str | list | None = None
