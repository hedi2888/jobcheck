"""Configuration de l'API principale, lue dans le .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from scripts.db import load_env


def to_async_url(url: str) -> str:
    """postgresql://... -> postgresql+asyncpg://... (pilote asynchrone, compatible Windows)."""
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class ApiSettings:
    database_url: str
    ai_service_url: str
    cors_origins: list[str] = field(default_factory=list)
    ai_timeout_s: float = 120.0


def get_api_settings() -> ApiSettings:
    load_env()
    origins = os.environ.get("CORS_ORIGINS") or "http://localhost:5173"
    return ApiSettings(
        database_url=to_async_url(os.environ.get("DATABASE_URL", "")),
        ai_service_url=(os.environ.get("AI_SERVICE_URL") or "http://localhost:8001").rstrip("/"),
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
    )
