from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Severity = Literal["low", "medium", "high", "critical"]
Category = Literal["database", "network", "deployment", "application", "resource", "auth_config", "other"]
Environment = Literal["dev", "staging", "production", "test"]


# ---------- requests ----------
class EvidenceIn(BaseModel):
    source: str = Field("pasted", max_length=200)
    content: str


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field("", max_length=5000)
    severity: Severity
    category: Category
    environment: Environment
    service: str = Field(min_length=1, max_length=100)
    simulated: bool = False
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=5)


class IncidentPatch(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    severity: Optional[Severity] = None
    category: Optional[Category] = None
    environment: Optional[Environment] = None
    service: Optional[str] = Field(None, min_length=1, max_length=100)


class TransitionIn(BaseModel):
    target: str
    reason: Optional[str] = None


class DecisionIn(BaseModel):
    decision: Literal["accepted", "rejected", "deferred"]
    note: Optional[str] = Field(None, max_length=2000)
    decided_by: str = Field("engineer", max_length=100)


class ActionResult(BaseModel):
    action: str = Field(min_length=1, max_length=1000)
    result: Literal["worked", "failed", "partial", "unknown"] = "unknown"


class OutcomeIn(BaseModel):
    root_cause: str = Field("", max_length=3000)
    root_cause_status: Literal["CONFIRMED", "SUSPECTED", "UNKNOWN"] = "UNKNOWN"
    actions: list[ActionResult] = Field(default_factory=list, max_length=20)
    verification_method: str = Field("", max_length=2000)
    verification_passed: Optional[bool] = None
    feedback: str = Field("", max_length=3000)
    applicability: str = Field("", max_length=2000)
    verified_by: str = Field("", max_length=100)


# ---------- LLM output (validated before anything is stored) ----------
class Ref(BaseModel):
    evidence_id: str
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)


class Observation(BaseModel):
    statement: str = Field(max_length=600)
    evidence_refs: list[Ref] = Field(default_factory=list, max_length=8)


class Hypothesis(BaseModel):
    statement: str = Field(max_length=600)
    confidence: Literal["low", "medium", "high"] = "low"
    supporting_evidence_refs: list[Ref] = Field(default_factory=list, max_length=8)
    contradicting_evidence: str = Field("", max_length=600)
    missing_evidence: str = Field("", max_length=600)


class HistoricalComparison(BaseModel):
    memory_id: str
    relevant: bool
    why: str = Field("", max_length=600)
    similarities: list[str] = Field(default_factory=list, max_length=6)
    differences: list[str] = Field(default_factory=list, max_length=6)
    outcome_status: str = ""
    caveats: str = Field("", max_length=600)


class RecommendationDraft(BaseModel):
    action: str = Field(max_length=800)
    kind: Literal["diagnostic", "change"] = "diagnostic"
    rationale: str = Field("", max_length=600)
    expected_signal: str = Field("", max_length=400)
    evidence_refs: list[Ref] = Field(default_factory=list, max_length=6)
    memory_ids: list[str] = Field(default_factory=list, max_length=6)


class InvestigationOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    summary: str = Field(max_length=800)
    affected_components: list[str] = Field(default_factory=list, max_length=10)
    observations: list[Observation] = Field(default_factory=list, max_length=12)
    hypotheses: list[Hypothesis] = Field(default_factory=list, max_length=5)
    historical_comparisons: list[HistoricalComparison] = Field(default_factory=list, max_length=8)
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    next_diagnostic_step: str = Field("", max_length=800)
    recommendations: list[RecommendationDraft] = Field(default_factory=list, max_length=6)

    @field_validator("hypotheses", "recommendations", mode="before")
    @classmethod
    def _cap(cls, v, info):
        # Models sometimes overshoot list caps; truncate instead of failing the whole investigation.
        limit = {"hypotheses": 5, "recommendations": 6}[info.field_name]
        return v[:limit] if isinstance(v, list) else v
