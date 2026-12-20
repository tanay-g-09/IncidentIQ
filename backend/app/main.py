import secrets
from contextlib import asynccontextmanager
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import lifecycle, preprocess
from .config import Settings, get_settings
from .db import Base, engine, get_db
from .hindsight_adapter import HindsightMemory, MemoryProvider, MemoryUnavailable
from .investigation import InvestigationConflict, run_investigation
from .llm import GroqProvider, LLMProvider
from .models import AuditEvent, Evidence, Incident, Investigation, MemoryReference, Outcome, Recommendation
from .outcome import derive_status, retain_outcome
from .schemas import DecisionIn, EvidenceIn, IncidentCreate, IncidentPatch, OutcomeIn, TransitionIn


@lru_cache
def _llm() -> LLMProvider:
    return GroqProvider(get_settings())


@lru_cache
def _memory() -> MemoryProvider:
    return HindsightMemory(get_settings())


def get_llm() -> LLMProvider:
    return _llm()


def get_memory() -> MemoryProvider:
    return _memory()


def require_token(x_api_token: str | None = Header(default=None), s: Settings = Depends(get_settings)):
    if s.api_token and not (x_api_token and secrets.compare_digest(x_api_token, s.api_token)):
        raise HTTPException(401, "Missing or invalid X-API-Token")


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="IncidentIQ API", version="1.0.0", lifespan=lifespan)
_s = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in _s.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])


# ---------------- serializers ----------------
def _iso(d):
    return d.isoformat() if d else None


def ser_incident(i: Incident) -> dict:
    return {"id": i.id, "ref": i.ref, "title": i.title, "description": i.description, "severity": i.severity,
            "category": i.category, "environment": i.environment, "service": i.service, "status": i.status,
            "simulated": i.simulated, "created_at": _iso(i.created_at), "updated_at": _iso(i.updated_at),
            "resolved_at": _iso(i.resolved_at), "allowed_transitions": lifecycle.allowed(i.status)}


def ser_evidence(e: Evidence) -> dict:
    p = e.pack or {}
    return {"id": e.id, "source": e.source, "checksum": e.checksum, "redaction_count": e.redaction_count,
            "line_count": e.line_count, "created_at": _iso(e.created_at), "content": e.content,
            "summary": {k: p.get(k) for k in ("total_lines", "level_counts", "time_range", "total_groups", "omitted_groups", "omitted_lines", "injection_like_lines")},
            "groups": p.get("groups", [])}


def ser_inv(v: Investigation) -> dict:
    return {"id": v.id, "incident_id": v.incident_id, "status": v.status, "error": v.error, "provider": v.provider,
            "model": v.model, "prompt_version": v.prompt_version, "memory_status": v.memory_status,
            "memory_message": v.memory_message, "result": v.result, "warnings": v.warnings, "truncation": v.truncation,
            "input_tokens": v.input_tokens, "output_tokens": v.output_tokens, "llm_calls": v.llm_calls,
            "llm_retries": v.llm_retries, "latency_ms": v.latency_ms, "created_at": _iso(v.created_at),
            "memory_refs": [ser_memref(m) for m in v.memory_refs]}


def ser_memref(m: MemoryReference) -> dict:
    return {"id": m.id, "operation": m.operation, "memory_id": m.memory_id, "source_incident_ref": m.source_incident_ref,
            "outcome_status": m.outcome_status, "text": m.text, "score": m.score, "created_at": _iso(m.created_at)}


def ser_rec(r: Recommendation) -> dict:
    return {"id": r.id, "investigation_id": r.investigation_id, "action": r.action, "kind": r.kind, "rationale": r.rationale,
            "expected_signal": r.expected_signal, "evidence_refs": r.evidence_refs, "historical_incidents": r.memory_ids,
            "risk": r.risk, "risk_reasons": r.risk_reasons, "approval_required": r.approval_required, "status": r.status,
            "decision_note": r.decision_note, "decided_by": r.decided_by, "decided_at": _iso(r.decided_at), "created_at": _iso(r.created_at)}


def ser_outcome(o: Outcome) -> dict:
    return {"id": o.id, "root_cause": o.root_cause, "root_cause_status": o.root_cause_status, "actions": o.actions,
            "verification_method": o.verification_method, "verification_passed": o.verification_passed,
            "feedback": o.feedback, "applicability": o.applicability, "verified_by": o.verified_by,
            "outcome_status": o.outcome_status, "retain_status": o.retain_status, "retain_message": o.retain_message,
            "created_at": _iso(o.created_at)}


def _audit(db: Session, incident_id: str | None, action: str, target: str = "", meta: dict | None = None, actor: str = "engineer"):
    db.add(AuditEvent(incident_id=incident_id, actor=actor, action=action, target=target, meta=meta or {}))


def _get_incident(db: Session, id_or_ref: str) -> Incident:
    inc = db.get(Incident, id_or_ref) or db.execute(select(Incident).where(Incident.ref == id_or_ref)).scalar_one_or_none()
    if not inc:
        raise HTTPException(404, "Incident not found")
    return inc


def _add_evidence(db: Session, inc: Incident, e: EvidenceIn, s: Settings) -> Evidence:
    if len(inc.evidence) >= s.max_evidence_per_incident:
        raise HTTPException(422, f"At most {s.max_evidence_per_incident} evidence items per incident")
    try:
        text = preprocess.validate_text(e.content, s.max_evidence_bytes)
    except preprocess.EvidenceError as ex:
        raise HTTPException(422, str(ex))
    redacted, n = preprocess.redact(text)
    pack = preprocess.build_pack(redacted, s.max_signature_groups, s.max_excerpt_chars)
    ev = Evidence(incident_id=inc.id, source=e.source or "pasted", content=redacted, checksum=preprocess.sha256(text),
                  redaction_count=n, line_count=len(redacted.split("\n")), pack=pack)
    db.add(ev)
    inc.evidence.append(ev)
    return ev


# ---------------- health / settings ----------------
@app.get("/health")
def health(db: Session = Depends(get_db), mem: MemoryProvider = Depends(get_memory), llm: LLMProvider = Depends(get_llm)):
    try:
        db.execute(select(1))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"api": "ok", "database": "ok" if db_ok else "down", "memory": mem.status()["state"],
            "llm": "configured" if llm.available() else "not_configured"}


@app.get("/api/settings/status", dependencies=[Depends(require_token)])
def settings_status(mem: MemoryProvider = Depends(get_memory), llm: LLMProvider = Depends(get_llm), s: Settings = Depends(get_settings)):
    return {"llm": {"provider": llm.name, "model": llm.model, "configured": llm.available()},
            "memory": mem.status(),
            "limits": {"max_evidence_bytes": s.max_evidence_bytes, "max_evidence_per_incident": s.max_evidence_per_incident,
                       "max_signature_groups": s.max_signature_groups, "recall_top_k": s.recall_top_k},
            "privacy": "Secrets are redacted before storage and before any text is sent to the model. Raw originals are not stored."}


# ---------------- incidents ----------------
@app.post("/api/incidents", status_code=201, dependencies=[Depends(require_token)])
def create_incident(body: IncidentCreate, db: Session = Depends(get_db), s: Settings = Depends(get_settings)):
    inc = Incident(ref="INC-" + uuid.uuid4().hex[:8].upper(), title=body.title, description=body.description,
                   severity=body.severity, category=body.category, environment=body.environment,
                   service=body.service, simulated=body.simulated)
    db.add(inc)
    db.flush()
    for e in body.evidence:
        _add_evidence(db, inc, e, s)
    _audit(db, inc.id, "incident_created", inc.ref)
    db.commit()
    return ser_incident(inc)


@app.get("/api/incidents", dependencies=[Depends(require_token)])
def list_incidents(q: str | None = None, status: str | None = None, severity: str | None = None, category: str | None = None,
                   environment: str | None = None, service: str | None = None, page: int = Query(1, ge=1),
                   page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    stmt = select(Incident)
    for col, val in ((Incident.status, status), (Incident.severity, severity), (Incident.category, category),
                     (Incident.environment, environment), (Incident.service, service)):
        if val:
            stmt = stmt.where(col == val)
    if q:
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{esc}%"
        stmt = stmt.where(or_(*(c.ilike(like, escape="\\") for c in (Incident.title, Incident.description, Incident.ref, Incident.service))))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(Incident.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [ser_incident(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@app.get("/api/incidents/{iid}", dependencies=[Depends(require_token)])
def get_incident(iid: str, db: Session = Depends(get_db)):
    inc = _get_incident(db, iid)
    audit = db.execute(select(AuditEvent).where(AuditEvent.incident_id == inc.id).order_by(AuditEvent.created_at)).scalars().all()
    return {**ser_incident(inc), "evidence": [ser_evidence(e) for e in inc.evidence],
            "investigations": [ser_inv(v) for v in inc.investigations],
            "recommendations": [ser_rec(r) for r in inc.recommendations],
            "outcomes": [ser_outcome(o) for o in inc.outcomes],
            "audit": [{"actor": a.actor, "action": a.action, "target": a.target, "meta": a.meta, "created_at": _iso(a.created_at)} for a in audit]}


@app.patch("/api/incidents/{iid}", dependencies=[Depends(require_token)])
def patch_incident(iid: str, body: IncidentPatch, db: Session = Depends(get_db)):
    inc = _get_incident(db, iid)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for k, v in changes.items():
        setattr(inc, k, v)
    _audit(db, inc.id, "incident_updated", inc.ref, {"fields": list(changes)})
    db.commit()
    return ser_incident(inc)


@app.post("/api/incidents/{iid}/transition", dependencies=[Depends(require_token)])
def transition(iid: str, body: TransitionIn, db: Session = Depends(get_db)):
    inc = _get_incident(db, iid)
    verified = any(o.outcome_status == "VERIFIED" for o in inc.outcomes)
    try:
        lifecycle.check(inc.status, body.target, body.reason, verified)
    except lifecycle.TransitionError as e:
        raise HTTPException(409, str(e))
    prev = inc.status
    inc.status = body.target
    inc.resolved_at = datetime.now(timezone.utc) if body.target == "RESOLVED" else (None if prev == "RESOLVED" else inc.resolved_at)
    _audit(db, inc.id, "status_change", inc.ref, {"from": prev, "to": body.target, "reason": body.reason})
    db.commit()
    return ser_incident(inc)


@app.post("/api/incidents/{iid}/evidence", status_code=201, dependencies=[Depends(require_token)])
def add_evidence(iid: str, body: EvidenceIn, db: Session = Depends(get_db), s: Settings = Depends(get_settings)):
    inc = _get_incident(db, iid)
    ev = _add_evidence(db, inc, body, s)
    _audit(db, inc.id, "evidence_added", inc.ref, {"source": ev.source, "redactions": ev.redaction_count})
    db.commit()
    return ser_evidence(ev)


# ---------------- investigations ----------------
@app.post("/api/incidents/{iid}/investigations", status_code=201, dependencies=[Depends(require_token)])
def start_investigation(iid: str, force: bool = False, db: Session = Depends(get_db), llm: LLMProvider = Depends(get_llm),
                        mem: MemoryProvider = Depends(get_memory), s: Settings = Depends(get_settings)):
    inc = _get_incident(db, iid)
    try:
        inv, reused = run_investigation(db, inc, llm, mem, s, force=force)
    except InvestigationConflict as e:
        raise HTTPException(409, str(e))
    return {**ser_inv(inv), "reused": reused}


@app.get("/api/investigations/{vid}", dependencies=[Depends(require_token)])
def get_investigation(vid: str, db: Session = Depends(get_db)):
    v = db.get(Investigation, vid)
    if not v:
        raise HTTPException(404, "Investigation not found")
    return ser_inv(v)


# ---------------- recommendations & outcomes ----------------
@app.post("/api/recommendations/{rid}/decision", dependencies=[Depends(require_token)])
def decide(rid: str, body: DecisionIn, db: Session = Depends(get_db)):
    r = db.get(Recommendation, rid)
    if not r:
        raise HTTPException(404, "Recommendation not found")
    if r.status in ("accepted", "rejected"):
        raise HTTPException(409, f"This recommendation was already {r.status}; decisions are final (see audit trail)")
    if r.status == "superseded":
        raise HTTPException(409, "This recommendation belongs to an older analysis and was superseded by a newer investigation")
    if r.approval_required and body.decision == "accepted" and not (body.note and body.note.strip()):
        raise HTTPException(422, "Accepting a recommendation that requires approval needs an approval note")
    r.status, r.decision_note, r.decided_by, r.decided_at = body.decision, body.note, body.decided_by, datetime.now(timezone.utc)
    _audit(db, r.incident_id, f"recommendation_{body.decision}", r.id, {"risk": r.risk, "approval_required": r.approval_required, "note": body.note}, actor=body.decided_by)
    db.commit()
    return ser_rec(r)


@app.post("/api/incidents/{iid}/outcome", status_code=201, dependencies=[Depends(require_token)])
def record_outcome(iid: str, body: OutcomeIn, db: Session = Depends(get_db), mem: MemoryProvider = Depends(get_memory)):
    inc = _get_incident(db, iid)
    o = Outcome(incident_id=inc.id, root_cause=body.root_cause, root_cause_status=body.root_cause_status,
                actions=[a.model_dump() for a in body.actions], verification_method=body.verification_method,
                verification_passed=body.verification_passed, feedback=body.feedback, applicability=body.applicability,
                verified_by=body.verified_by, outcome_status=derive_status(body))
    o.created_at = datetime.now(timezone.utc)
    db.add(o)
    inc.outcomes.append(o)
    retain_outcome(inc, o, mem)  # never raises; failure is recorded on the outcome
    db.add(MemoryReference(incident_id=inc.id, operation="retain", source_incident_ref=inc.ref, outcome_status=o.outcome_status,
                           text=o.retain_message[:500]))
    _audit(db, inc.id, "outcome_recorded", inc.ref, {"outcome_status": o.outcome_status, "retain_status": o.retain_status})
    db.commit()
    return ser_outcome(o)


@app.post("/api/outcomes/{oid}/retain", dependencies=[Depends(require_token)])
def retry_retain(oid: str, db: Session = Depends(get_db), mem: MemoryProvider = Depends(get_memory)):
    o = db.get(Outcome, oid)
    if not o:
        raise HTTPException(404, "Outcome not found")
    retain_outcome(o.incident, o, mem)
    _audit(db, o.incident_id, "outcome_retain_retry", o.id, {"retain_status": o.retain_status})
    db.commit()
    return ser_outcome(o)


# ---------------- memory ----------------
@app.get("/api/memory/search", dependencies=[Depends(require_token)])
def memory_search(q: str = Query(min_length=2, max_length=500), db: Session = Depends(get_db), mem: MemoryProvider = Depends(get_memory),
                  s: Settings = Depends(get_settings)):
    from .investigation import _group_memories
    if not mem.enabled:
        return {"state": "disabled", "message": "Memory is disabled", "results": []}
    try:
        hits = mem.recall(q, s.recall_top_k)
    except MemoryUnavailable as e:
        return {"state": "unavailable", "message": str(e), "results": []}
    groups = _group_memories(db, hits, own_ref="", top_k=s.recall_top_k * 2)
    return {"state": "ok", "message": "", "results": groups}


@app.post("/api/memory/reflect", dependencies=[Depends(require_token)])
def memory_reflect(body: dict, mem: MemoryProvider = Depends(get_memory)):
    q = (body.get("query") or "").strip()
    if len(q) < 3:
        raise HTTPException(422, "query is required")
    if not mem.enabled:
        return {"state": "disabled", "text": None}
    try:
        return {"state": "ok", **mem.reflect(q[:500])}
    except MemoryUnavailable as e:
        return {"state": "unavailable", "message": str(e), "text": None}


# ---------------- analytics & patterns ----------------
@app.get("/api/analytics/overview", dependencies=[Depends(require_token)])
def analytics(db: Session = Depends(get_db)):
    incs = db.execute(select(Incident)).scalars().all()
    by = lambda attr: {k: sum(1 for i in incs if getattr(i, attr) == k) for k in sorted({getattr(i, attr) for i in incs})}  # noqa: E731
    open_ = [i for i in incs if i.status != "RESOLVED"]
    res_hours = [(i.resolved_at - i.created_at).total_seconds() / 3600 for i in incs if i.resolved_at and i.created_at]
    recs = db.execute(select(Recommendation)).scalars().all()
    outs = db.execute(select(Outcome)).scalars().all()
    invs = db.execute(select(Investigation)).scalars().all()
    done = [v for v in invs if v.status == "completed"]
    tok = [(v.input_tokens or 0) + (v.output_tokens or 0) for v in done if v.input_tokens is not None]
    lat = [v.latency_ms for v in done if v.latency_ms is not None]
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    dates = [i.created_at for i in incs]
    return {
        "sample": {"incidents": len(incs), "date_range": [_iso(min(dates)), _iso(max(dates))] if dates else None},
        "incidents": {"total": len(incs), "open": len(open_), "critical_open": sum(1 for i in open_ if i.severity == "critical"),
                      "by_status": by("status"), "by_severity": by("severity"), "by_category": by("category")},
        "resolution": {"resolved_count": len(res_hours), "mean_hours_to_resolve": avg(res_hours)},
        "recommendations": {"total": len(recs), **{k: sum(1 for r in recs if r.status == k) for k in ("proposed", "accepted", "rejected", "deferred", "superseded")}},
        "outcomes": {"total": len(outs), **{k: sum(1 for o in outs if o.outcome_status == k) for k in ("VERIFIED", "UNVERIFIED", "FAILED", "PARTIAL")},
                     "retained": sum(1 for o in outs if o.retain_status == "retained")},
        "investigations": {"total": len(invs), "completed": len(done), "failed": sum(1 for v in invs if v.status == "failed"),
                           "memory_status": {k: sum(1 for v in invs if v.memory_status == k) for k in sorted({v.memory_status for v in invs})},
                           "avg_tokens": avg(tok), "avg_latency_ms": avg(lat), "avg_llm_calls": avg([v.llm_calls for v in done])},
    }


@app.get("/api/patterns", dependencies=[Depends(require_token)])
def patterns(db: Session = Depends(get_db)):
    incs = db.execute(select(Incident)).scalars().all()
    groups: dict[tuple, list[Incident]] = {}
    for i in incs:
        groups.setdefault((i.service, i.category), []).append(i)
    out = []
    for (svc, cat), items in groups.items():
        if len(items) < 2:
            continue
        confirmed = [o.root_cause for i in items for o in i.outcomes if o.outcome_status == "VERIFIED" and o.root_cause]
        out.append({"service": svc, "category": cat, "count": len(items), "confidence": "established" if len(items) >= 4 else "tentative",
                    "incident_refs": [i.ref for i in items], "verified_root_causes": confirmed,
                    "date_range": [_iso(min(i.created_at for i in items)), _iso(max(i.created_at for i in items))]})
    out.sort(key=lambda g: -g["count"])
    return {"sample_size": len(incs), "min_group_size": 2, "patterns": out,
            "note": "Groups are (service, category) with at least 2 incidents; fewer than 4 is labelled tentative."}
