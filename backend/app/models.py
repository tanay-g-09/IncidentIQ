"""Canonical application records (PostgreSQL / SQLite). Hindsight holds contextual memory, not these."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ref: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # human id, e.g. INC-3F9A2C1B
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), index=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    environment: Mapped[str] = mapped_column(String(30), index=True)
    service: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(20), default="NEW", index=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    evidence = relationship("Evidence", back_populates="incident", cascade="all, delete-orphan", order_by="Evidence.created_at")
    investigations = relationship("Investigation", back_populates="incident", cascade="all, delete-orphan", order_by="Investigation.created_at")
    recommendations = relationship("Recommendation", back_populates="incident", cascade="all, delete-orphan", order_by="Recommendation.created_at")
    outcomes = relationship("Outcome", back_populates="incident", cascade="all, delete-orphan", order_by="Outcome.created_at")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    source: Mapped[str] = mapped_column(String(200))  # filename or "pasted"
    content: Mapped[str] = mapped_column(Text)  # REDACTED text (raw secrets are never stored)
    checksum: Mapped[str] = mapped_column(String(64))  # sha256 of the original submission
    redaction_count: Mapped[int] = mapped_column(Integer, default=0)
    line_count: Mapped[int] = mapped_column(Integer, default=0)
    pack: Mapped[dict] = mapped_column(JSON, default=dict)  # deterministic evidence pack (groups, signatures)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    incident = relationship("Incident", back_populates="evidence")


class Investigation(Base):
    __tablename__ = "investigations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|completed|failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(String(50), default="")
    model: Mapped[str] = mapped_column(String(100), default="")
    prompt_version: Mapped[str] = mapped_column(String(20), default="")
    memory_status: Mapped[str] = mapped_column(String(30), default="not_attempted")  # recalled|no_relevant_memory|unavailable|disabled
    memory_message: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)  # validated model output
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    truncation: Mapped[dict] = mapped_column(JSON, default=dict)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    llm_retries: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    incident = relationship("Incident", back_populates="investigations")
    memory_refs = relationship("MemoryReference", back_populates="investigation", cascade="all, delete-orphan")


class MemoryReference(Base):
    __tablename__ = "memory_references"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    investigation_id: Mapped[str | None] = mapped_column(ForeignKey("investigations.id"), nullable=True)
    operation: Mapped[str] = mapped_column(String(20))  # recall | retain
    memory_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_incident_ref: Mapped[str | None] = mapped_column(String(30), nullable=True)
    outcome_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    investigation = relationship("Investigation", back_populates="memory_refs")


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"))
    action: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(15))  # diagnostic | change
    rationale: Mapped[str] = mapped_column(Text, default="")
    expected_signal: Mapped[str] = mapped_column(Text, default="")
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    memory_ids: Mapped[list] = mapped_column(JSON, default=list)
    risk: Mapped[str] = mapped_column(String(10))  # low|medium|high (assigned by backend policy)
    risk_reasons: Mapped[list] = mapped_column(JSON, default=list)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(12), default="proposed")  # proposed|accepted|rejected|deferred
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    incident = relationship("Incident", back_populates="recommendations")


class Outcome(Base):
    __tablename__ = "outcomes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    root_cause: Mapped[str] = mapped_column(Text, default="")
    root_cause_status: Mapped[str] = mapped_column(String(12))  # CONFIRMED|SUSPECTED|UNKNOWN
    actions: Mapped[list] = mapped_column(JSON, default=list)  # [{action, result}]
    verification_method: Mapped[str] = mapped_column(Text, default="")
    verification_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")
    applicability: Mapped[str] = mapped_column(Text, default="")
    verified_by: Mapped[str] = mapped_column(String(100), default="")
    outcome_status: Mapped[str] = mapped_column(String(12))  # VERIFIED|UNVERIFIED|FAILED|PARTIAL (derived by backend)
    retain_status: Mapped[str] = mapped_column(String(12), default="pending")  # pending|retained|failed|disabled
    retain_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    incident = relationship("Incident", back_populates="outcomes")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    actor: Mapped[str] = mapped_column(String(100), default="engineer")
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(100), default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
