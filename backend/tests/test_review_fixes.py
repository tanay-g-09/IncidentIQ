"""Regression tests for behaviour added/fixed in the end-to-end review."""
import json
from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.hindsight_adapter import HindsightMemory, MemoryUnavailable
from app.models import Investigation

from .conftest import TestSession, good_output, make_incident
from .test_api_flow import investigate, outcome_body


def _inv(client, inc, force=False):
    r = client.post(f"/api/incidents/{inc['id']}/investigations" + ("?force=true" if force else ""))
    assert r.status_code == 201, r.text
    return r.json()


# ---------- token / runtime efficiency ----------
def test_model_payload_is_compact_and_cites_original_line_numbers(client, llm):
    inc = make_incident(client)
    _inv(client, inc)
    user = llm.calls[0][1]
    body = json.loads(user.split("\n", 1)[1])
    g = body["evidence"][0]["groups"][0]
    assert set(g) <= {"lines", "count", "level", "text", "ts"}          # no duplicated signature / derived flags
    assert g["lines"] == [1, 2] and g["count"] == 2
    assert ", " not in user.split("\n", 1)[1][:200]                       # compact separators
    assert "memory_status" in body                                        # absence of history is explained, not silent


def test_identical_inputs_reuse_previous_investigation_without_llm_call(client, llm):
    inc = make_incident(client)
    first = _inv(client, inc)
    again = _inv(client, inc)
    assert again["reused"] is True and again["id"] == first["id"] and len(llm.calls) == 1
    assert len(client.get(f"/api/incidents/{inc['id']}").json()["investigations"]) == 1
    forced = _inv(client, inc, force=True)
    assert forced["reused"] is False and forced["id"] != first["id"] and len(llm.calls) == 2


def test_new_evidence_invalidates_reuse(client, llm):
    inc = make_incident(client)
    _inv(client, inc)
    client.post(f"/api/incidents/{inc['id']}/evidence", json={"source": "b", "content": "ERROR a brand new failure mode"})
    assert _inv(client, inc)["reused"] is False and len(llm.calls) == 2


def test_new_recalled_memory_invalidates_reuse(client, llm, mem):
    first_inc = make_incident(client)
    inc = make_incident(client, title="orders-api connection timeouts again")
    _inv(client, inc)
    client.post(f"/api/incidents/{first_inc['id']}/outcome", json=outcome_body())   # memory changes between runs
    llm.outputs = [good_output()]
    assert _inv(client, inc)["reused"] is False


def test_failed_investigations_are_never_reused(client, llm):
    llm.configured = False
    inc = make_incident(client)
    assert _inv(client, inc)["status"] == "failed"
    llm.configured = True
    again = _inv(client, inc)
    assert again["status"] == "completed" and again["reused"] is False


# ---------- recommendations ----------
def test_rerun_supersedes_open_recommendations_but_keeps_decided_ones(client, llm):
    inc = make_incident(client)
    _inv(client, inc)
    recs = client.get(f"/api/incidents/{inc['id']}").json()["recommendations"]
    low = next(r for r in recs if r["risk"] == "low")
    client.post(f"/api/recommendations/{low['id']}/decision", json={"decision": "accepted", "decided_by": "me"})
    _inv(client, inc, force=True)
    recs = client.get(f"/api/incidents/{inc['id']}").json()["recommendations"]
    by_status = [r["status"] for r in recs]
    assert by_status.count("accepted") == 1 and by_status.count("superseded") == 1 and by_status.count("proposed") == 2
    stale = next(r for r in recs if r["status"] == "superseded")
    assert client.post(f"/api/recommendations/{stale['id']}/decision", json={"decision": "accepted", "note": "n"}).status_code == 409


def test_decisions_are_final(client):
    inc = make_incident(client)
    _inv(client, inc)
    low = next(r for r in client.get(f"/api/incidents/{inc['id']}").json()["recommendations"] if r["risk"] == "low")
    assert client.post(f"/api/recommendations/{low['id']}/decision", json={"decision": "rejected"}).status_code == 200
    assert client.post(f"/api/recommendations/{low['id']}/decision", json={"decision": "accepted"}).status_code == 409
    d = client.post(f"/api/recommendations/{low['id']}/decision", json={"decision": "deferred"})
    assert d.status_code == 409


# ---------- integrity ----------
def test_verified_requires_a_stated_root_cause(client):
    inc = make_incident(client)
    o = client.post(f"/api/incidents/{inc['id']}/outcome", json=outcome_body(root_cause="   ")).json()
    assert o["outcome_status"] != "VERIFIED"
    assert client.post(f"/api/incidents/{inc['id']}/outcome", json=outcome_body()).json()["outcome_status"] == "VERIFIED"


def test_stale_running_investigation_is_recovered_but_fresh_one_blocks(client):
    inc = make_incident(client)
    db = TestSession()
    fresh = Investigation(incident_id=inc["id"], status="running")
    db.add(fresh)
    db.commit()
    assert client.post(f"/api/incidents/{inc['id']}/investigations").status_code == 409
    fresh.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db.commit()
    r = client.post(f"/api/incidents/{inc['id']}/investigations")
    assert r.status_code == 201
    db.expire_all()
    assert db.get(Investigation, fresh.id).status == "failed"
    db.close()


def test_search_treats_percent_and_underscore_literally(client):
    make_incident(client, title="disk at 100% on node")
    make_incident(client, title="plain incident")
    assert client.get("/api/incidents", params={"q": "100%"}).json()["total"] == 1
    assert client.get("/api/incidents", params={"q": "%"}).json()["total"] == 1
    assert client.get("/api/incidents", params={"q": "_"}).json()["total"] == 0


# ---------- memory adapter resilience ----------
class _Boom:
    calls = 0

    def create_bank(self, *a, **k):
        _Boom.calls += 1
        raise ConnectionError("refused")


def test_circuit_breaker_fails_fast_after_a_failure():
    _Boom.calls = 0
    m = HindsightMemory(Settings())
    m._client = _Boom()
    for _ in range(3):
        try:
            m.recall("q", 3)
            raise AssertionError("should have raised")
        except MemoryUnavailable:
            pass
    assert _Boom.calls == 1                      # later calls did not touch the network
    m._down_until = 0                            # breaker window elapsed
    try:
        m.recall("q", 3)
    except MemoryUnavailable:
        pass
    assert _Boom.calls == 2


def test_memory_status_probe_is_cached(monkeypatch):
    import httpx
    hits = []

    class R:
        status_code = 200

    monkeypatch.setattr(httpx, "get", lambda *a, **k: hits.append(1) or R())
    m = HindsightMemory(Settings())
    assert m.status()["state"] == "up" and m.status()["state"] == "up"
    assert len(hits) == 1
