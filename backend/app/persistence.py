"""Accumulation des événements d'une analyse et enregistrement en base."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import Analysis, AuditLog, CitedOffer

SOURCE_FIELDS = ("rank", "job_id", "fraudulent", "excerpt", "dense_score", "sparse_score", "rrf_score", "rerank_score")
AUDIT_STEPS = {"retrieval_ms": "retrieval", "scoring_ms": "scoring", "llm_ms": "llm", "total_ms": "total"}


@dataclass
class AnalysisRecorder:
    """Reçoit les événements un par un et garde tout ce qu'il faut enregistrer."""

    offer_text: str
    session_id: uuid.UUID | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    sources: list[dict] = field(default_factory=list)
    verdict: dict = field(default_factory=dict)
    tokens: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    error: str | None = None
    status: str = "completed"

    def add(self, event: dict) -> None:
        kind, data = event.get("type"), event.get("data")
        if kind == "sources":
            self.sources = data or []
        elif kind == "verdict":
            self.verdict = data or {}
        elif kind == "token":
            self.tokens.append(data or "")
        elif kind == "error":
            self.error = data
        elif kind == "metadata":
            self.metadata = data or {}

    def to_model(self) -> Analysis:
        if self.status == "completed" and not self.verdict:
            self.status = "error"
        analysis = Analysis(
            id=self.id,
            session_id=self.session_id,
            offer_text=self.offer_text,
            risk_score=self.verdict.get("risk_score"),
            risk_level=self.verdict.get("risk_level"),
            signals=self.verdict.get("signals", []),
            explanation="".join(self.tokens),
            status=self.status,
            error=self.error,
            ttft_ms=self.metadata.get("ttft_ms"),
            total_ms=self.metadata.get("total_ms"),
        )
        analysis.sources = [CitedOffer(**{k: s.get(k) for k in SOURCE_FIELDS}) for s in self.sources]
        return analysis

    def audit_logs(self) -> list[AuditLog]:
        model = self.metadata.get("model")
        return [
            AuditLog(
                analysis_id=self.id,
                step=step,
                latency_ms=int(self.metadata[key]),
                model=model if step == "llm" else None,
            )
            for key, step in AUDIT_STEPS.items()
            if self.metadata.get(key) is not None
        ]


async def save(session: AsyncSession, recorder: AnalysisRecorder) -> Analysis:
    analysis = recorder.to_model()
    session.add(analysis)
    session.add_all(recorder.audit_logs())
    await session.commit()
    return analysis


async def get_analysis(session: AsyncSession, analysis_id: uuid.UUID) -> Analysis | None:
    return await session.get(Analysis, analysis_id)


async def list_history(session: AsyncSession, session_id: uuid.UUID | None, limit: int) -> list[Analysis]:
    query = select(Analysis).order_by(Analysis.created_at.desc()).limit(limit)
    if session_id is not None:
        query = query.where(Analysis.session_id == session_id)
    return list((await session.scalars(query)).all())
