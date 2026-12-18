"""Explicit incident state machine. The backend is the only authority on legal transitions."""

TRANSITIONS: dict[str, list[str]] = {
    "NEW": ["TRIAGED", "INVESTIGATING"],
    "TRIAGED": ["INVESTIGATING"],
    "INVESTIGATING": ["AWAITING_APPROVAL", "RESOLVING", "ESCALATED"],
    "ESCALATED": ["INVESTIGATING"],
    "AWAITING_APPROVAL": ["RESOLVING", "INVESTIGATING"],
    "RESOLVING": ["VERIFYING", "FAILED"],
    "FAILED": ["INVESTIGATING"],
    "VERIFYING": ["RESOLVED", "REOPENED"],
    "RESOLVED": ["REOPENED"],
    "REOPENED": ["INVESTIGATING"],
}
REASON_REQUIRED = {"REOPENED", "ESCALATED", "FAILED"}
STATUSES = set(TRANSITIONS)
OPEN_STATUSES = STATUSES - {"RESOLVED"}


class TransitionError(Exception):
    pass


def allowed(current: str) -> list[str]:
    return TRANSITIONS.get(current, [])


def check(current: str, target: str, reason: str | None, has_verified_outcome: bool) -> None:
    if target not in allowed(current):
        raise TransitionError(f"Illegal transition {current} -> {target}. Allowed: {allowed(current) or 'none'}")
    if target in REASON_REQUIRED and not (reason and reason.strip()):
        raise TransitionError(f"A reason is required to move to {target}")
    if target == "RESOLVED" and not has_verified_outcome:
        raise TransitionError("RESOLVED requires a recorded outcome with status VERIFIED (confirmed cause + passed verification)")
