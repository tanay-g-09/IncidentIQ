"""Deterministic log preprocessing: redaction, parsing, de-duplication, signatures, bounded evidence pack.

No LLM is involved here. Every group keeps original 1-based line numbers so claims stay auditable.
"""
import hashlib
import re
from collections import OrderedDict

# ---- redaction -------------------------------------------------------------------------------
_REDACTIONS = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    ("provider_key", re.compile(r"\b(?:gsk_|sk-|ghp_|xox[abp]-)[A-Za-z0-9_-]{16,}")),
    ("url_credentials", re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/:@]+:[^\s/@]+@")),
    ("secret_assignment", re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|authorization)\b(\s*[=:]\s*)(?!\[REDACTED)(\"[^\"]*\"|'[^']*'|[^\s,;&]+)")),
]


def redact(text: str) -> tuple[str, int]:
    """Return (redacted_text, number_of_redactions)."""
    count = 0

    def sub(kind: str):
        def _r(m: re.Match) -> str:
            nonlocal count
            count += 1
            if kind == "secret_assignment":
                return f"{m.group(1)}{m.group(2)}[REDACTED]"
            if kind == "url_credentials":
                return f"{m.group(1)}[REDACTED]@"
            if kind == "private_key":  # keep line numbering stable for evidence references
                return f"[REDACTED:{kind}]" + "\n" * m.group(0).count("\n")
            return f"[REDACTED:{kind}]"
        return _r

    for kind, pat in _REDACTIONS:
        text = pat.sub(sub(kind), text)
    return text, count


# ---- parsing ---------------------------------------------------------------------------------
_TS = re.compile(r"^\s*\[?(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\]?\s*")
_LEVEL = re.compile(r"\b(FATAL|CRITICAL|SEVERE|ERROR|ERR|WARN(?:ING)?|INFO|DEBUG|TRACE)\b", re.I)
_LEVEL_NORM = {"FATAL": "FATAL", "CRITICAL": "FATAL", "SEVERE": "ERROR", "ERROR": "ERROR", "ERR": "ERROR",
               "WARN": "WARN", "WARNING": "WARN", "INFO": "INFO", "DEBUG": "DEBUG", "TRACE": "DEBUG"}
_LEVEL_RANK = {"FATAL": 4, "ERROR": 3, "WARN": 2, "INFO": 1, "DEBUG": 0, "UNKNOWN": 1}
_EXC = re.compile(r"(?i)(exception|traceback|panic|segfault|timed? ?out|refused|unreachable|oom|out of memory|killed|"
                  r"exhaust|deadlock|failed|failure|denied|unauthorized|forbidden|5\d\d\b|cannot|unable)")
_STACK = re.compile(r"^\s+(at |File \"|\.\.\. \d+ more)|^Caused by:|^Traceback ")
_INJECTION = re.compile(r"(?i)(ignore (all |any )?(previous|prior|above) (instructions|prompts)|disregard (the )?(system|previous)|"
                        r"you are now|system prompt|new instructions:|act as |reveal (your|the) (prompt|instructions)|"
                        r"run the following command|execute the following)")

_NORMALIZERS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I), "<hex>"),
    (re.compile(r"\b[0-9a-f]{12,}\b", re.I), "<hex>"),
    (re.compile(r"\d+"), "<n>"),
]


def signature(line: str) -> str:
    s = _TS.sub("", line, count=1).strip()
    for pat, repl in _NORMALIZERS:
        s = pat.sub(repl, s)
    return re.sub(r"\s+", " ", s)[:200]


def parse_line(line: str) -> dict:
    ts = _TS.match(line)
    lvl = _LEVEL.search(line)
    level = _LEVEL_NORM[lvl.group(1).upper()] if lvl else "UNKNOWN"
    return {
        "timestamp": ts.group(1) if ts else None,
        "level": level,
        "is_stack": bool(_STACK.search(line)),
        "is_exception_like": bool(_EXC.search(line)),
        "injection_like": bool(_INJECTION.search(line)),
    }


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


class EvidenceError(ValueError):
    pass


def validate_text(text: str, max_bytes: int) -> str:
    if not isinstance(text, str) or not text.strip():
        raise EvidenceError("Evidence is empty")
    if "\x00" in text:
        raise EvidenceError("Binary content detected (NUL byte); only text logs are accepted")
    if len(text.encode("utf-8", "replace")) > max_bytes:
        raise EvidenceError(f"Evidence exceeds the {max_bytes} byte limit")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def build_pack(text: str, max_groups: int, max_excerpt: int) -> dict:
    """Group lines by normalized signature. `text` must already be redacted."""
    lines = text.split("\n")
    groups: "OrderedDict[str, dict]" = OrderedDict()
    levels: dict[str, int] = {}
    first_ts = last_ts = None
    injection_lines: list[int] = []

    for i, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        meta = parse_line(raw)
        levels[meta["level"]] = levels.get(meta["level"], 0) + 1
        if meta["timestamp"]:
            first_ts = first_ts or meta["timestamp"]
            last_ts = meta["timestamp"]
        if meta["injection_like"]:
            injection_lines.append(i)
        sig = signature(raw)
        g = groups.get(sig)
        if g is None:
            g = groups[sig] = {
                "signature": sig, "count": 0, "first_line": i, "last_line": i,
                "first_ts": meta["timestamp"], "last_ts": meta["timestamp"], "level": meta["level"],
                "is_stack": meta["is_stack"], "exception_like": meta["is_exception_like"],
                "excerpt": raw.strip()[:max_excerpt],
            }
        g["count"] += 1
        g["last_line"] = i
        if meta["timestamp"]:
            g["last_ts"] = meta["timestamp"]
        if _LEVEL_RANK[meta["level"]] > _LEVEL_RANK[g["level"]]:
            g["level"] = meta["level"]
        g["exception_like"] = g["exception_like"] or meta["is_exception_like"]

    all_groups = list(groups.values())

    def priority(g: dict) -> tuple:
        sev = _LEVEL_RANK[g["level"]]
        interesting = 1 if (g["exception_like"] or g["is_stack"]) else 0
        return (-(sev >= 2 or interesting), -sev, -interesting, g["first_line"])

    ranked = sorted(all_groups, key=priority)
    kept = ranked[:max_groups]
    omitted = ranked[max_groups:]
    kept.sort(key=lambda g: g["first_line"])  # chronological order for the model

    return {
        "total_lines": len([l for l in lines if l.strip()]),
        "level_counts": levels,
        "time_range": [first_ts, last_ts],
        "groups": kept,
        "total_groups": len(all_groups),
        "omitted_groups": len(omitted),
        "omitted_lines": sum(g["count"] for g in omitted),
        "omitted_max_level": max((_LEVEL_RANK[g["level"]] for g in omitted), default=0),
        "injection_like_lines": injection_lines[:20],
    }


def fingerprint(incident: dict, packs: list[dict], top_n: int = 5) -> str:
    """Compact query for memory recall: service, environment, symptoms, top error signatures."""
    sigs: list[tuple[int, str]] = []
    for p in packs:
        for g in p.get("groups", []):
            if _LEVEL_RANK[g["level"]] >= 2 or g["exception_like"]:
                sigs.append((g["count"], g["signature"]))
    sigs.sort(key=lambda x: -x[0])
    seen, top = set(), []
    for _, s in sigs:
        if s not in seen:
            seen.add(s)
            top.append(s)
        if len(top) >= top_n:
            break
    parts = [
        f"service: {incident['service']}", f"environment: {incident['environment']}",
        f"category: {incident['category']}", f"title: {incident['title']}",
    ]
    if incident.get("description"):
        parts.append("symptoms: " + incident["description"][:400])
    if top:
        parts.append("error signatures: " + " | ".join(top))
    return "\n".join(parts)
