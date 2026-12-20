"""Adapter over the real Hindsight OSS service (via the official `hindsight-client`).

Nothing in this module fakes memory. If Hindsight is unreachable the methods raise MemoryUnavailable and
callers label the investigation as memory-unavailable.
"""
import time
from dataclasses import dataclass, field
from typing import Protocol

from .config import Settings

RETAIN_MISSION = (
    "Retain durable, reusable incident-investigation knowledge: service/component, environment, observed symptoms, "
    "error signatures, confirmed or suspected root cause, actions tried and whether each worked or failed, how the "
    "outcome was verified, and the conditions under which the knowledge applies. Always keep the outcome_status "
    "(VERIFIED, UNVERIFIED, FAILED, PARTIAL) attached to the facts. Do not treat suspected causes as confirmed. "
    "Ignore noisy raw log lines."
)
REFLECT_MISSION = (
    "You summarize recurring incident patterns for engineers. Distinguish verified facts from unverified or failed "
    "attempts, say when there is not enough history, and never invent incidents."
)


class MemoryUnavailable(Exception):
    pass


@dataclass
class MemoryHit:
    id: str
    text: str
    document_id: str | None
    tags: list[str] = field(default_factory=list)
    type: str | None = None
    score: float | None = None


class MemoryProvider(Protocol):
    enabled: bool

    def status(self) -> dict: ...
    def recall(self, query: str, top_k: int) -> list[MemoryHit]: ...
    def retain(self, record_text: str, document_id: str, tags: list[str], metadata: dict) -> dict: ...
    def reflect(self, query: str) -> dict: ...


class HindsightMemory:
    def __init__(self, settings: Settings):
        self.s = settings
        self.enabled = settings.hindsight_enabled
        self._client = None
        self._bank_ready = False
        self._down_until = 0.0      # circuit breaker: after a failure, fail fast instead of waiting on timeouts again
        self._status_cache: tuple[float, dict] | None = None

    BREAKER_SECONDS = 20.0

    def _check_breaker(self) -> None:
        if time.monotonic() < self._down_until:
            raise MemoryUnavailable("Memory service recently failed; skipping calls for a few seconds")

    def _trip(self) -> None:
        self._down_until = time.monotonic() + self.BREAKER_SECONDS

    def _get_client(self):
        if not self.enabled:
            raise MemoryUnavailable("Hindsight is disabled (HINDSIGHT_ENABLED=false)")
        if self._client is None:
            from hindsight_client import Hindsight  # imported lazily so the app still boots without it
            self._client = Hindsight(base_url=self.s.hindsight_url, api_key=self.s.hindsight_api_key or None,
                                     timeout=float(self.s.hindsight_timeout_s))
        return self._client

    def _ensure_bank(self) -> None:
        self._check_breaker()
        if self._bank_ready:
            return
        c = self._get_client()
        try:
            c.create_bank(self.s.hindsight_bank, retain_mission=RETAIN_MISSION, reflect_mission=REFLECT_MISSION)
        except Exception as e:  # noqa: BLE001 - any transport/API failure means memory is unavailable
            self._trip()
            raise MemoryUnavailable(f"Could not create/configure memory bank: {type(e).__name__}: {str(e)[:200]}")
        self._bank_ready = True

    def status(self) -> dict:
        if not self.enabled:
            return {"state": "disabled", "message": "HINDSIGHT_ENABLED=false", "url": self.s.hindsight_url, "bank": self.s.hindsight_bank}
        import httpx
        if self._status_cache and time.monotonic() - self._status_cache[0] < 10:
            return self._status_cache[1]
        res = self._probe(httpx)
        self._status_cache = (time.monotonic(), res)
        return res

    def _probe(self, httpx) -> dict:
        try:
            r = httpx.get(f"{self.s.hindsight_url.rstrip('/')}/health", timeout=5)
            ok = r.status_code == 200
            return {"state": "up" if ok else "down", "message": "" if ok else f"HTTP {r.status_code}",
                    "url": self.s.hindsight_url, "bank": self.s.hindsight_bank}
        except Exception as e:  # noqa: BLE001
            return {"state": "down", "message": f"{type(e).__name__}", "url": self.s.hindsight_url, "bank": self.s.hindsight_bank}

    def recall(self, query: str, top_k: int) -> list[MemoryHit]:
        self._ensure_bank()
        try:
            resp = self._get_client().recall(bank_id=self.s.hindsight_bank, query=query,
                                             max_tokens=self.s.recall_max_tokens, budget="mid")
        except Exception as e:  # noqa: BLE001
            self._trip()
            raise MemoryUnavailable(f"Recall failed: {type(e).__name__}: {str(e)[:200]}")
        hits = []
        for r in (resp.results or []):
            scores = getattr(r, "scores", None)
            score = None
            if scores is not None:
                score = getattr(scores, "combined", None) or getattr(scores, "final", None)
                if score is None and isinstance(scores, dict):
                    score = scores.get("combined") or scores.get("final")
            hits.append(MemoryHit(id=str(r.id), text=r.text or "", document_id=r.document_id,
                                  tags=list(r.tags or []), type=r.type, score=score if isinstance(score, (int, float)) else None))
        return hits  # grouping and top-k selection happen in the investigation layer

    def retain(self, record_text: str, document_id: str, tags: list[str], metadata: dict) -> dict:
        self._ensure_bank()
        try:
            resp = self._get_client().retain(bank_id=self.s.hindsight_bank, content=record_text, document_id=document_id,
                                             tags=tags, metadata={k: str(v) for k, v in metadata.items()},
                                             context="Incident outcome record from IncidentIQ", update_mode="replace")
        except Exception as e:  # noqa: BLE001
            self._trip()
            raise MemoryUnavailable(f"Retain failed: {type(e).__name__}: {str(e)[:200]}")
        return {"success": bool(getattr(resp, "success", True)), "operation_id": getattr(resp, "operation_id", None),
                "items_count": getattr(resp, "items_count", None)}

    def reflect(self, query: str) -> dict:
        self._ensure_bank()
        try:
            resp = self._get_client().reflect(bank_id=self.s.hindsight_bank, query=query, budget="low")
        except Exception as e:  # noqa: BLE001
            self._trip()
            raise MemoryUnavailable(f"Reflect failed: {type(e).__name__}: {str(e)[:200]}")
        return {"text": resp.text, "abstained": getattr(resp, "abstained", None)}
