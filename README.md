# IncidentIQ

Evidence-led incident investigation with real organizational memory ([Hindsight](https://hindsight.vectorize.io)).
Built from `IncidentIQ_Complete_Product_Development_Plan.docx`.

Flow: create incident → logs are redacted + de-duplicated (no LLM) → Hindsight **recall** → one structured LLM call →
backend validates evidence references and assigns risk → human decides → outcome recorded → Hindsight **retain**.

## Run it (quickest, no Docker)

```bash
# 1. backend  (SQLite, works with no keys; AI + memory degrade visibly)
cd backend
pip install -r requirements.txt
export GROQ_API_KEY=...            # optional, free key from console.groq.com
uvicorn app.main:app --port 8000

# 2. frontend (new terminal)
cd frontend && npm install && npm run dev      # http://localhost:5173

# 3. tests
cd backend && python -m pytest -q          # 58 backend tests
cd frontend && npm test                    # 9 Vitest tests
```

## Run everything with real memory (Docker)

```bash
cp .env.example .env        # put your GROQ_API_KEY in it
docker compose up --build   # UI http://localhost:8080, API :8000, Hindsight :8888 (control plane :9999)
```

Without Docker you can also run Hindsight yourself (`pip install hindsight-api`, give it an LLM key, port 8888) and set `HINDSIGHT_URL`.

## Evaluate (needs real Hindsight + real LLM)

```bash
python eval/run_eval.py --api http://localhost:8000        # 3 history incidents + 6 test incidents (all simulated)
HINDSIGHT_ENABLED=false  # restart backend on a fresh DB, rerun, compare results.json  -> memory ablation
```
It reports automatic checks; **relevance and quality still need your own review**. T4–T6 are the held-out set.

## What is verified vs. not

| Claim | Status |
|---|---|
| Redaction, grouping, truncation, injection flagging, lifecycle rules, risk policy, outcome labelling, degraded modes, analytics | **Tested** (58 pytest tests pass) |
| Evidence refs / memory ids invented by the model are dropped; model cannot set risk or outcome status | **Tested** with a fake LLM |
| Groq adapter retry/backoff/usage parsing | **Tested** against mocked HTTP |
| UI renders and the main flow works in a real browser | **Checked** with a scripted Playwright journey (create → investigate → decide → outcome → resolve), a stand-in LLM, and axe-core (no violations on all six pages); no horizontal overflow at 320/390/768/1024 px; keyboard skip-link, mobile menu and reduced-motion checked. The journey script is a local helper and is not in the repo. |
| Frontend hooks / API error handling | **Tested** (9 Vitest tests: stale responses, debounce, count-up, error text, timeouts, force flag) |
| Re-running with identical input, superseded suggestions, final decisions, circuit breaker for an unreachable Hindsight | **Tested** (`tests/test_review_fixes.py`) |
| Hindsight client calls (`create_bank`, `retain`, `recall`, `reflect`) | **Written against the installed `hindsight-client` 1.3.3 signatures; NOT run against a live Hindsight server** (needs an LLM key + model downloads, unavailable where this was built). The failure path (server unreachable → "memory unavailable") *was* exercised with the real client. |
| Real-LLM investigation quality, token numbers, memory ablation | **Not measured.** Run `eval/run_eval.py`. |
| `docker-compose.yml` | **Not run.** The Hindsight image/env names need checking against the release you use. |

First thing to do on your machine: run the stack, create an outcome, and confirm it appears in the Memory explorer and is recalled by a similar new incident. If the recall result shape differs, fix `app/hindsight_adapter.py` (it is the only file that touches Hindsight).

## UI notes
Top navbar (collapses to a menu on mobile). The LaserFlow background ([React Bits](https://reactbits.dev), `frontend/src/LaserFlow.tsx`) is one persistent layer: full effect, cursor-reactive, landing on the dashboard panel on Home; dimmed, frozen and pushed to the right edge on other pages so data stays readable and the GPU idles. It falls back to a plain dark gradient without WebGL2, and honours reduced-motion. Verified in headless Chromium (software GL) only; check performance on your own hardware.

## Behaviour worth knowing
- Re-running an investigation with identical evidence, memory and model reuses the previous result (no LLM call, notice shown); "Run again anyway" forces a fresh run and marks older suggestions as superseded. Decisions are final once recorded.
- The LLM payload is compact (grouped log lines, at most 3 memory facts) to save tokens. Savings were not measured against a real model.
- After a Hindsight failure, calls are skipped for 20 s so the UI doesn't wait on timeouts each time.

## Known limitations (deliberate for the MVP)
- No login. `API_TOKEN` is a shared-secret stopgap and the UI does not send it; put real auth in front before hosting.
- Tables are created with `create_all`, not Alembic migrations.
- Plain CSS (dark theme only) rather than Tailwind; no committed browser end-to-end suite (the Playwright journey was a local check).
- Investigation runs synchronously inside the request (~10–40 s). A duplicate-click guard exists, but there is no job queue.
- Recall relevance is whatever Hindsight returns; the model decides applicability, and we show similarities/differences. Hindsight chunks a retained incident into facts, so recalled text may be partial.
- Secrets are redacted by regex; it will not catch everything. Don't paste customer data.
- Risk classification is keyword-based and intentionally conservative; it is a guardrail, not a proof of safety.

## Layout
`backend/app` API, `preprocess.py` (no LLM), `risk.py`, `lifecycle.py`, `investigation.py`, `outcome.py`, `hindsight_adapter.py`, `llm.py` ·
`backend/prompts` versioned prompt · `frontend/src` React UI · `eval/` dataset + harness.
