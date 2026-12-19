"""Persistance relationnelle (SQLAlchemy 2.0 async) : historique des analyses.

Correspondance avec les noms des slides de la séance 4 :
    Analysis    <-> SessionQuery  (une offre analysée et son verdict)
    CitedOffer  <-> CitedChunk    (offres similaires citées, ForeignKey vers l'analyse)
    AuditLog    <-> AuditLog      (latence de chaque étape, modèle utilisé)
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, Uuid, func
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    offer_text: Mapped[str] = mapped_column(Text)
    risk_score: Mapped[float | None] = mapped_column(Float)
    risk_level: Mapped[str | None] = mapped_column(String(10))
    signals: Mapped[list] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="completed")  # completed | aborted | error
    error: Mapped[str | None] = mapped_column(Text)
    ttft_ms: Mapped[int | None] = mapped_column(Integer)
    total_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    sources: Mapped[list[CitedOffer]] = relationship(back_populates="analysis", cascade="all, delete-orphan",
                                                     order_by="CitedOffer.rank", lazy="selectin")


class CitedOffer(Base):
    __tablename__ = "cited_offers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    job_id: Mapped[int] = mapped_column(Integer)
    fraudulent: Mapped[bool]
    excerpt: Mapped[str] = mapped_column(Text)
    dense_score: Mapped[float | None] = mapped_column(Float)
    sparse_score: Mapped[float | None] = mapped_column(Float)
    rrf_score: Mapped[float | None] = mapped_column(Float)
    rerank_score: Mapped[float | None] = mapped_column(Float)

    analysis: Mapped[Analysis] = relationship(back_populates="sources")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("analyses.id", ondelete="SET NULL"),
                                                          index=True)
    step: Mapped[str] = mapped_column(String(20))  # retrieval | scoring | llm | total
    latency_ms: Mapped[int] = mapped_column(Integer)
    model: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def make_engine(url: str) -> AsyncEngine:
    if not url:
        raise RuntimeError("DATABASE_URL manquant dans .env")
    return create_async_engine(url, pool_pre_ping=True)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_tables(engine: AsyncEngine) -> None:
    """Crée les tables si elles n'existent pas (job_offers et offer_chunks, côté IA, ne sont pas touchées)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
