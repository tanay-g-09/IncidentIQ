"""Deterministic risk policy. The model may *suggest*; this module decides risk and approval.

Nothing here (or anywhere in the backend) executes a command. Recommendations are text for a human.
"""
import re

_HIGH = re.compile(r"(?i)\b(drop|truncate|delete|rm\b|purge|wipe|format|rollback|roll back|revert|failover|fail over|"
                   r"reboot|restart|shutdown|shut down|terminate|kill|flush|downgrade|scale (?:down|to zero)|"
                   r"disable|revoke|rotate|migrate|reset)\b")
_CHANGE = re.compile(r"(?i)\b(increase|decrease|raise|lower|set|change|modify|update|edit|apply|patch|deploy|redeploy|"
                     r"enable|configure|add|remove|scale|resize|upgrade|replace|clear|re-?create|recreate)\b")
_READ_ONLY = re.compile(r"(?i)\b(check|inspect|view|review|look at|query|select|tail|grep|list|describe|compare|"
                        r"verify|confirm|monitor|measure|collect|capture|test connectivity|ping|trace|dump metrics|ask|"
                        r"examine|read|find|look for|correlate)\b")
_PROD = re.compile(r"(?i)prod")


def assess(action: str, kind_hint: str, environment: str) -> dict:
    reasons: list[str] = []
    high = _HIGH.search(action)
    change = _CHANGE.search(action)
    kind = "change" if (kind_hint == "change" or high or change) else "diagnostic"
    # A change verb always wins over a read-only verb ("check and restart" is a change).
    if high:
        risk = "high"
        reasons.append(f"Contains disruptive/destructive verb '{high.group(0)}'")
    elif change:
        risk = "medium"
        reasons.append(f"Alters configuration or state ('{change.group(0)}')")
    elif kind_hint == "change":
        risk = "medium"
        reasons.append("Model classified this as a change")
    else:
        risk = "low"
        if not _READ_ONLY.search(action):
            risk = "medium"
            reasons.append("Could not confirm the action is read-only")
        else:
            reasons.append("Read-only diagnostic")
    if risk != "low" and _PROD.search(environment or ""):
        reasons.append("Target environment is production")
        if risk == "medium":
            risk = "high"
    return {
        "kind": kind,
        "risk": risk,
        "risk_reasons": reasons,
        "approval_required": risk != "low" or kind == "change",
    }
