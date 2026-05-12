# QA Runbook — Quick Smoke

Ten-minute, ~$1 end-to-end smoke test. Run after a fresh clone (or before a demo) to confirm Phases 0-4 are working: **Crawl -> Audit -> Simulate -> Analyze**, with the Streamlit UI as the entry point.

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

This runs `uv sync`, `playwright install chromium`, copies `.env.example` -> `.env` if missing, applies Alembic migrations, and installs pre-commit hooks.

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

## 4. UI smoke — the ten-minute happy path (Demo flow)

```bash
make ui   # opens http://localhost:8501
```

The sidebar shows five pages. The default landing surface is **Demo a Prospect URL** — that's the smoke test path.

Sidebar entries:

| Page | Purpose |
|---|---|
| **Demo a Prospect URL** | Guided stepper. Default landing. Three commit points across four phases. |
| **Run History** | Every persisted run; drill into the 5-tab detail view. |
| **Advanced Trigger** | Per-phase trigger cards for re-runs and power-user flows. |
| **Resume** | Pick up an interrupted run from its last checkpoint. |
| **Models & Pricing** | Configured models + cost calculator. |

### Step 1 — Crawl + Audit (free)

Default landing -> **Demo a Prospect URL**.

- URL: `https://example.com`
- Vertical: `plumbing` (only one configured today)
- City: `Austin`, State: `TX`
- Click **Run crawl + audit**.

The stepper's Crawl + Audit dots turn from `pending` to `running` to `done` within ~30-60s. Result state shows:
- Score card (number + band: Critical/Poor/Adequate/Strong)
- Top fixes (sorted by points lost)
- Expanders for full checker results, crawl summary, and business facts

Projected cost: `$0.00` (no LLM calls).

### Step 2 — Simulate (paid)

In the same demo session, click **Continue to Simulate ▶**.

- Models multiselect defaults to every configured model — **deselect all but the cheapest** to keep this smoke under ~$0.50.
- The "Projected cost" metric updates live.
- Optional: click **Preview cost (dry-run, free)** to see per-model breakdown without spending.
- Click `▶ Run simulate ($X.XX)`.

Stepper's Simulate dot goes `running` -> `done`. Expect ~1-3 minutes and ~$0.10-0.50. Result state shows:
- Headline metrics (queries, total cost, grounded %, avg latency)
- Per-model breakdown table
- Sample response inspector (pick any row, see the full LLM response with citations)

### Step 3 — Analyze (paid, cheap)

Click **Continue to Analyze ▶**.

- Judge sample rate slider — leave at 1.0 for the smoke, or drag to 0.2 to minimize cost.
- Click `▶ Run analyze ($X.XX)`.

Stepper's Analyze dot goes `running` -> `done`. Expect ~30-60s and ~$0.05-0.15. Result state shows:
- Headline metrics (appeared %, avg rank, hallucinations, judge cost)
- Citation type breakdown
- Top competitors (if any)
- Hallucinations table (if any)

Footer banner: "Demo complete. Spent $X.XX total." with **Open in Run History ->** and **Run a new demo** buttons.

### Step 4 — Inspect in Run History

Sidebar -> **Run History** (or click the "Open in Run History" button). Two runs from the demo session should appear at the top, badged "★ part of current demo session". Click the simulate run to drill in. Confirm all five tabs render content:

| Tab | What you should see |
|---|---|
| **Crawl** | Page count, snapshot manifest, antibot signals |
| **Audit** | Numerical score + band, check-result rows with severity + remediation hints |
| **Simulate** | Query count, grounding %, per-response inspector with citations |
| **Analyze** | Appearance rate, competitor mentions (table), hallucination log (may be empty — that's fine) |
| **Errors / Raw** | Errors should be empty; config snapshot present |

If all five tabs render without empty/error states, the product is functionally healthy.

## 5. Success signals & common failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| `BrowserType.launch: Executable doesn't exist at ...chromium-NNNN...` | Playwright browser missing or wrong revision | `uv run playwright install chromium` |
| `Missing ANTHROPIC_API_KEY` (or similar) when running Simulate | Key not in `.env`, or `make ui` was started before the key was added | Add to `.env`, restart `make ui` (env is read at process start) |
| Demo stepper stuck on `running` for >5min | Worker thread crashed silently before its first log line | Check the terminal where `make ui` is running for the traceback; also `tail -f data/logs/$(date +%F).jsonl` |
| Run History shows zero runs | `data/aeo.db` was wiped between trigger and view, or migrations weren't run | Sidebar shows `DB · \`data/aeo.db\``; run `make migrate` if the DB file is missing |
| Cost preview shows $0 but a real Simulate produces non-zero | Expected: dry-run uses estimates from the local query bank; live run uses actual token counts. Small variance is normal. | No action |
| Demo page shows "What's this?" terms but no popovers | `st.popover` requires Streamlit 1.40+ | Already pinned in `pyproject.toml`; falls back to `caption` if unavailable |

## 6. Cleanup

```bash
make ui-clean   # wipes data/ entirely: DB, snapshots, logs, checkpoints
```

Useful between smoke passes when you want a virgin state. Safe — there's no production data here.

## Appendix A — Advanced Trigger smoke (per-phase)

The pre-demo flow lives on the **Advanced Trigger** page for re-running individual phases or testing the underlying drivers. Same data ends up in **Run History**, just minted via four separate `run_id`s instead of two.

### Crawl
**Advanced Trigger** -> **Crawl** card. URL `https://example.com`. Click **Run crawl**. Projected cost: `$0.00`.

### Audit
**Advanced Trigger** -> **Audit (crawl + audit DAG)** card. Same URL. Click **Run audit**. Crawl + audit phases flip to `completed`. Still `$0.00`.

### Simulate
**Advanced Trigger** -> **Simulate** card. **Existing domain**: `example.com` (skips crawl since you just crawled it). Leave the URL field blank. Models multiselect: leave only the cheapest. Click **Preview cost (dry run)** first; confirm small. Then **Run simulate**.

### Analyze (re-judge)
**Advanced Trigger** -> **Analyze (re-judge an existing run)** card. Paste the run_id from the prior Simulate. Drag judge sample rate to `0.2`. Click **Re-judge (run analyze)**.

## Out of scope (covered by future runbooks)

- Resume flow (kill mid-run, restart, hit Resume page)
- CLI parity (running the same flows via `aeo crawl/audit/simulate/analyze`)
- Multiple verticals beyond `plumbing`
- `make ui-seed` to pre-populate demo content
- Fresh-clone simulation (`rm -rf .venv data && make bootstrap`)
- Migration round-trip (`make migrate-roundtrip`)
- Phase 5+ features (intel leaderboard, remediate, report, batch, scan) — not yet implemented
