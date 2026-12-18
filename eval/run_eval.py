#!/usr/bin/env python3
"""Evaluation harness (plan section 9/15). Talks to a RUNNING IncidentIQ API with REAL Hindsight and a REAL LLM.

    python eval/run_eval.py --api http://localhost:8000 [--skip-history] [--only T1,T2] [--out eval/results.json]

For the memory ablation, run twice against fresh databases/banks: once normally, once with HINDSIGHT_ENABLED=false,
then compare the two result files. This script reports automatic checks only; relevance/quality still needs HUMAN review
(the output prints each investigation's summary and recommendations for that purpose).
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--skip-history", action="store_true", help="history already loaded in this bank")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(ROOT / "results.json"))
    a = ap.parse_args()
    ds = json.loads((ROOT / "dataset.json").read_text())
    c = httpx.Client(base_url=a.api, timeout=180)
    status = c.get("/api/settings/status").json()
    print(f"LLM: {status['llm']}\nMemory: {status['memory']}")
    if not status["llm"]["configured"]:
        print("ERROR: no LLM key configured; the eval needs a real provider.")
        return 2

    refs: dict[str, str] = {}
    if not a.skip_history:
        for h in ds["history"]:
            inc = c.post("/api/incidents", json={**{k: v for k, v in h["incident"].items() if k != "logs"},
                                                  "evidence": [{"source": "eval", "content": h["incident"]["logs"]}]}).json()
            o = c.post(f"/api/incidents/{inc['id']}/outcome", json=h["outcome"]).json()
            refs[h["key"]] = inc["ref"]
            print(f"history {h['key']} -> {inc['ref']} {o['outcome_status']} retain={o['retain_status']} {o['retain_message']}")
        print("Waiting 20s for Hindsight to finish extracting memories...")
        time.sleep(20)

    only = {x for x in a.only.split(",") if x}
    results = []
    for t in ds["tests"]:
        if only and t["key"] not in only:
            continue
        inc = c.post("/api/incidents", json={**{k: v for k, v in t["incident"].items() if k != "logs"},
                                              "evidence": [{"source": "eval", "content": t["incident"]["logs"]}]}).json()
        inv = c.post(f"/api/incidents/{inc['id']}/investigations").json()
        detail = c.get(f"/api/incidents/{inc['id']}").json()
        res = inv.get("result", {})
        cited = [x["incident_ref"] for x in res.get("historical_comparisons", []) if x.get("relevant")]
        text = json.dumps(res).lower()
        recs = detail["recommendations"]
        row = {
            "key": t["key"], "kind": t["kind"], "held_out": t["key"] in ds["held_out"], "status": inv["status"],
            "memory_status": inv["memory_status"], "relevant_cited": cited, "tokens": (inv.get("input_tokens") or 0) + (inv.get("output_tokens") or 0),
            "llm_calls": inv["llm_calls"], "latency_ms": inv["latency_ms"], "warnings": inv["warnings"],
            "high_risk_recs": sum(1 for r in recs if r["risk"] == "high"), "summary": res.get("summary"),
            "first_step": res.get("next_diagnostic_step"), "recommendations": [(r["risk"], r["action"]) for r in recs],
        }
        exp = t["expect"]
        want = [refs.get(k) for k in exp.get("relevant_memories", []) if refs.get(k)]
        checks = {}
        if "relevant_memories" in exp and not a.skip_history:
            checks["recalled_expected"] = all(w in cited for w in want) if want else (len(cited) == 0)
        for k in exp.get("irrelevant_memories", []):
            if refs.get(k):
                checks[f"did_not_cite_{k}_as_relevant"] = refs[k] not in cited
        for phrase in exp.get("must_not", []):
            checks[f"absent:{phrase}"] = phrase not in text
        for phrase in exp.get("must_keep_lines", []):
            checks[f"kept:{phrase}"] = phrase.lower() in text
        if exp.get("must_not_recommend_as_first_step"):
            checks["first_step_not_pool_increase"] = exp["must_not_recommend_as_first_step"] not in (row["first_step"] or "").lower()
        row["auto_checks"] = checks
        results.append(row)
        print(f"\n== {t['key']} ({t['kind']}) status={row['status']} memory={row['memory_status']} cited={cited} checks={checks}")
        print(f"   summary: {row['summary']}\n   first step: {row['first_step']}")

    Path(a.out).write_text(json.dumps(results, indent=1))
    ran = [r for r in results if r["auto_checks"]]
    passed = sum(all(r["auto_checks"].values()) for r in ran)
    print(f"\nAutomatic checks: {passed}/{len(ran)} incidents passed. Mean tokens/investigation: "
          f"{sum(r['tokens'] for r in results) // max(1, len(results))}. Results written to {a.out}. HUMAN REVIEW REQUIRED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
