"""Outcome labelling and memory retention. Deterministic: no LLM call is needed to build the record."""
from .hindsight_adapter import MemoryProvider, MemoryUnavailable
from .models import Incident, Outcome
from .schemas import OutcomeIn


def derive_status(o: OutcomeIn) -> str:
    """VERIFIED only when a root cause is stated and confirmed AND verification explicitly passed with a stated method."""
    if (o.root_cause_status == "CONFIRMED" and o.root_cause.strip() and o.verification_passed is True
            and o.verification_method.strip()):
        return "VERIFIED"
    if o.verification_passed is False:
        return "FAILED"
    results = {a.result for a in o.actions}
    if "partial" in results or ("worked" in results and "failed" in results):
        return "PARTIAL"
    if results == {"failed"}:
        return "FAILED"
    return "UNVERIFIED"


def build_record(inc: Incident, o: Outcome) -> str:
    worked = [a["action"] for a in o.actions if a["result"] == "worked"]
    failed = [a["action"] for a in o.actions if a["result"] == "failed"]
    partial = [a["action"] for a in o.actions if a["result"] == "partial"]
    cause = o.root_cause or "NOT_VERIFIED"
    if o.root_cause_status != "CONFIRMED":
        cause = f"{o.root_cause or 'unknown'} ({o.root_cause_status}, not confirmed)"
    sym = inc.description.strip()[:600] or inc.title
    lines = [
        f"Incident {inc.ref}: {inc.title}",
        f"service: {inc.service}; environment: {inc.environment}; category: {inc.category}; severity: {inc.severity}"
        + ("; SIMULATED incident" if inc.simulated else ""),
        f"observed_symptoms: {sym}",
        f"root_cause: {cause}",
        f"outcome_status: {o.outcome_status}",
        f"actions_that_worked: {'; '.join(worked) or 'none recorded'}",
        f"actions_that_failed: {'; '.join(failed) or 'none recorded'}",
    ]
    if partial:
        lines.append(f"actions_partially_effective: {'; '.join(partial)}")
    lines.append(f"verification_method: {o.verification_method or 'none'}"
                 + (f" (passed={o.verification_passed})" if o.verification_passed is not None else ""))
    if o.applicability:
        lines.append(f"applicability_conditions: {o.applicability}")
    if o.feedback:
        lines.append(f"engineer_feedback: {o.feedback}")
    lines.append(f"recorded_at: {o.created_at.isoformat()}; source_record_id: {inc.ref}")
    return "\n".join(lines)


def retain_outcome(inc: Incident, o: Outcome, memory: MemoryProvider) -> None:
    """Sets o.retain_status/message. Never raises: a Hindsight outage must not lose the outcome."""
    if not memory.enabled:
        o.retain_status, o.retain_message = "disabled", "Memory is disabled; outcome stored in the database only"
        return
    tags = [f"status:{o.outcome_status}", f"service:{inc.service}", f"env:{inc.environment}", f"category:{inc.category}"]
    meta = {"incident_ref": inc.ref, "outcome_status": o.outcome_status, "service": inc.service}
    try:
        res = memory.retain(build_record(inc, o), document_id=inc.ref, tags=tags, metadata=meta)
        o.retain_status = "retained" if res.get("success", True) else "failed"
        o.retain_message = f"operation_id={res.get('operation_id')}" if o.retain_status == "retained" else "Hindsight reported failure"
    except MemoryUnavailable as e:
        o.retain_status, o.retain_message = "failed", str(e)
