# QA Runbook — Quick Smoke

Ten-minute, ~$1 end-to-end smoke test. Run after a fresh clone (or before a demo) to confirm Phases 0–4 are working: **Crawl → Audit → Simulate → Analyze**, with the Streamlit UI as the entry point.

Not exhaustive. Catches major breakage, not edge cases. For deeper coverage see `make check` (395 automated tests).

## Architecture in one paragraph

`make ui` is the only process. The Streamlit app *is* the backend — trigger actions spawn daemon threads inside the same Python process (`src/aeo/web/streamlit/worker.py`). There is no separate API server, queue, or worker. Killing `make ui` kills in-flight runs; LangGraph checkpoints under `data/aeo_checkpoints.db` survive on disk, which is what the **Resume** page is for. State lives in two SQLite files under `data/`. Credentials come from `.env` only (loaded by `APIKeys` in `src/aeo/config.py`); there is no in-UI key entry.

## 1. Prerequisites

- macOS or Linux, Python 3.12 via [`uv`](https://docs.astral.sh/uv/)
- `make`, `git`
- Docker is **not** required
- At least `ANTHROPIC_API_KEY` in `.env` (cheapest happy path). Other providers (OpenAI, Google, Perplexity) are optional.

## 2. One-time setup

```bash
make bootstrap
```

This runs `uv sync`, `playwright install chromium`, copies `.env.example` → `.env` if missing, applies Alembic migrations, and installs pre-commit hooks.

Then edit `.env` and fill in `ANTHROPIC_API_KEY=sk-ant-...`.

Verify:
- `data/aeo.db` exists
- `~/Library/Caches/ms-playwright/chromium-*` exists (macOS path)

If you ever see `Executable doesn't exist at ...chromium-XXXX...` later, Playwright bumped its required browser revision. Fix:

```bash
uv run playwright install chromium
```

## 3. Automated tests — gate before UI work

```bash
make check
```

Runs ruff lint + format check, mypy `--strict`, pytest (VCR replay, no live API calls), and gitleaks. Expect: all green. Failures here mean stop — the UI smoke won't be meaningful with a broken foundation.

## 4. UI smoke — the ten-minute happy path

```bash
make ui   # opens http://localhost:8501
```

Sidebar shows four pages. You'll spend the smoke on **Run Pipeline** and **All Runs**.

### Step 1 — Crawl
Sidebar → **Run Pipeline** → **Crawl** card.

- URL: `https://example.com`
- Leave defaults: vertical=`plumbing`, city=`Austin`, state=`TX`
- Click **Run crawl**

Below the cards, the live-progress section appears with four phase metrics. **Crawl** should flip to `running` then `completed` within ~30s. Projected cost is `$0.00`.

### Step 2 — Audit
**Run Pipeline** → **Audit (crawl + audit DAG)** card.

- URL: `https://example.com`
- Same defaults
- Click **Run audit**

Crawl + Audit phases both flip to `completed`. Still `$0.00` — audit is rule-based, no LLM calls.

### Step 3 — Simulate (the one that costs money)
**Run Pipeline** → **Simulate** card.

- **Existing domain**: `example.com` (skips crawl since you just crawled it). Leave the URL field blank.
- Vertical/city/state defaults are fine.
- **Models**: the multi-select defaults to two models — **deselect one to keep cost minimal**. Leave only the cheapest (Haiku or `gpt-4o-mini`).
- Click **Preview cost (dry run)** first. You'll get a `~20 queries × N models = $X.XXXX` estimate. Confirm it's small (< $1).
- Click **Run simulate**.

All four phases (Crawl-cached, Audit-cached, Simulate-active, Analyze-pending) update. Simulate runs the query bank against the model. Expect $0.10–0.50 and ~1–3 minutes.

### Step 4 — Analyze (re-judge)
**Run Pipeline** → **Analyze (re-judge an existing run)** card.

- Paste the run_id from Step 3 (visible in the success message and the URL `?run_id=...`).
- **Judge sample rate**: drag down to `0.2` to keep cost minimal (default is 1.0).
- Click **Re-judge (run analyze)**.

The cost preview shows `~N judge call(s) → projected $X.XXXX`. Cost ~$0.05–0.15. Analyze phase flips to `completed`.

### Step 5 — Inspect results
Sidebar → **All Runs**. Your run is at the top. Click it. Confirm all five tabs render content:

| Tab | What you should see |
|---|---|
| **Crawl** | Page count, snapshot manifest, antibot signals |
| **Audit** | Numerical score + band (e.g., "C / Below Average"), check-result rows with severity + remediation hints |
| **Simulate** | Query count, grounding %, per-response inspector with citations |
| **Analyze** | Appearance rate, competitor mentions (table), hallucination log (may be empty — that's fine) |
| **Errors / Raw** | Errors should be empty; config snapshot present |

If all five tabs render without empty/error states, the product is functionally healthy.

## 5. Success signals & common failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| `BrowserType.launch: Executable doesn't exist at ...chromium-NNNN...` | Playwright browser missing or wrong revision | `uv run playwright install chromium` |
| `Missing ANTHROPIC_API_KEY` (or similar) when running Simulate | Key not in `.env`, or `make ui` was started before the key was added | Add to `.env`, restart `make ui` (env is read at process start) |
| Progress section stuck on `pending` for all phases | Worker thread crashed silently before its first log line | Check the terminal where `make ui` is running for the traceback; also `tail -f data/logs/$(date +%F).jsonl` |
| All Runs shows zero runs | `data/aeo.db` was wiped between trigger and view, or migrations weren't run | Sidebar shows `DB: \`data/aeo.db\``; run `make migrate` if the DB file is missing |
| Cost preview shows $0 but a real Simulate produces non-zero | Expected: dry-run uses estimates from the local query bank; live run uses actual token counts. Small variance is normal. | No action |

## 6. Cleanup

```bash
make ui-clean   # wipes data/ entirely: DB, snapshots, logs, checkpoints
```

Useful between smoke passes when you want a virgin state. Safe — there's no production data here.

## Out of scope (covered by future runbooks)

- Resume flow (kill mid-run, restart, hit Resume page)
- CLI parity (running the same flows via `aeo crawl/audit/simulate/analyze`)
- Multiple verticals beyond `plumbing`
- `make ui-seed` to pre-populate demo content
- Fresh-clone simulation (`rm -rf .venv data && make bootstrap`)
- Migration round-trip (`make migrate-roundtrip`)
- Phase 5+ features (intel leaderboard, remediate, report, batch, scan) — not yet implemented
