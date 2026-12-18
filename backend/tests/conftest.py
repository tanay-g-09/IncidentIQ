"""Test doubles live ONLY here. The product code never substitutes them for Hindsight or the LLM."""
import json
import os
import re

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.pop("API_TOKEN", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import main  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.hindsight_adapter import MemoryHit, MemoryUnavailable  # noqa: E402
from app.llm import LLMError, LLMResult  # noqa: E402

TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class FakeMemory:
    """Test double: word-overlap recall over retained records. Mimics the adapter interface, nothing more."""
    def __init__(self):
        self.enabled = True
        self.down = False
        self.records: dict[str, dict] = {}
        self.recall_calls = 0

    def status(self):
        return {"state": "down" if self.down else "up", "message": "", "url": "fake", "bank": "test"}

    def recall(self, query, top_k):
        self.recall_calls += 1
        if self.down:
            raise MemoryUnavailable("fake outage")
        qw = set(re.findall(r"[a-z]{4,}", query.lower()))
        hits = []
        for doc, r in self.records.items():
            overlap = len(qw & set(re.findall(r"[a-z]{4,}", r["text"].lower())))
            if overlap >= 3:
                hits.append(MemoryHit(id=f"fact-{doc}", text=r["text"], document_id=doc, tags=r["tags"], score=float(overlap)))
        return sorted(hits, key=lambda h: -h.score)

    def retain(self, record_text, document_id, tags, metadata):
        if self.down:
            raise MemoryUnavailable("fake outage")
        self.records[document_id] = {"text": record_text, "tags": tags}
        return {"success": True, "operation_id": "op-1", "items_count": 1}

    def reflect(self, query):
        if self.down:
            raise MemoryUnavailable("fake outage")
        return {"text": "reflection", "abstained": False}


def good_output(**over) -> dict:
    out = {
        "summary": "Connection pool exhausted on orders-api",
        "affected_components": ["orders-api", "postgres"],
        "observations": [{"statement": "Pool timeouts repeated", "evidence_refs": [{"evidence_id": "E1", "line_start": 1, "line_end": 2}]}],
        "hypotheses": [{"statement": "Pool too small for load", "confidence": "medium",
                        "supporting_evidence_refs": [{"evidence_id": "E1", "line_start": 1, "line_end": 1}],
                        "contradicting_evidence": "", "missing_evidence": "Pool max setting"}],
        "historical_comparisons": [],
        "missing_information": ["Configured pool size"],
        "next_diagnostic_step": "Check active connections in pg_stat_activity",
        "recommendations": [
            {"action": "Check current pool usage and pg_stat_activity", "kind": "diagnostic", "rationale": "r", "expected_signal": "s",
             "evidence_refs": [], "memory_ids": []},
            {"action": "Restart the orders-api deployment", "kind": "diagnostic", "rationale": "r", "expected_signal": "s",
             "evidence_refs": [], "memory_ids": []},
        ],
    }
    out.update(over)
    return out


class FakeLLM:
    name, model = "fake", "fake-model"

    def __init__(self, outputs=None):
        self.configured = True
        self.outputs = outputs if outputs is not None else [good_output()]
        self.calls: list[tuple[str, str]] = []

    def available(self):
        return self.configured

    def complete_json(self, system, user):
        self.calls.append((system, user))
        o = self.outputs[min(len(self.calls) - 1, len(self.outputs) - 1)]
        if isinstance(o, Exception):
            raise o
        text = o if isinstance(o, str) else json.dumps(o)
        return LLMResult(text=text, model="fake-model", input_tokens=100, output_tokens=50, retries=0, latency_ms=10)


LOG = (
    "2026-12-01 10:00:01 ERROR orders-api HikariPool-1 - Connection is not available, request timed out after 30000ms\n"
    "2026-12-01 10:00:02 ERROR orders-api HikariPool-1 - Connection is not available, request timed out after 30001ms\n"
    "2026-12-01 10:00:03 WARN orders-api pool stats active=20 idle=0 waiting=14\n"
    "2026-12-01 10:00:04 INFO orders-api health check ok\n"
)


@pytest.fixture
def mem():
    return FakeMemory()


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def client(mem, llm):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    def _db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[main.get_db] = _db
    main.app.dependency_overrides[main.get_memory] = lambda: mem
    main.app.dependency_overrides[main.get_llm] = lambda: llm
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def incident_body(**over):
    b = {"title": "orders-api timeouts", "description": "Checkout requests failing with timeouts to the database",
         "severity": "high", "category": "database", "environment": "staging", "service": "orders-api",
         "evidence": [{"source": "app.log", "content": LOG}]}
    b.update(over)
    return b


def make_incident(client, **over) -> dict:
    r = client.post("/api/incidents", json=incident_body(**over))
    assert r.status_code == 201, r.text
    return r.json()
