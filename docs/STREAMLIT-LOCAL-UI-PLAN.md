# Streamlit Local UI Plan — AEO Platform (Phases 0–3)

## Context

The AEO Platform is currently CLI-only. Phases 0–2 (foundation + crawl + audit) are committed; Phase 3 (simulate) including 3c (`run_simulate()` driver + runner + LangGraph node) has landed in `src/aeo/orchestrate/driver.py` and `src/aeo/simulate/runner.py`. The CLI `aeo simulate` may still be wired up by a parallel agent.

The user wants a **local-only** Streamlit UI to see what's been built and exercise it interactively — view past runs, trigger new crawl/audit/simulate runs, and resume failed ones. This is distinct from `docs/DEMO-PLAN.md`, which targets a password-gated Cloud Run partner demo. That plan stays untouched; this plan reuses its file layout and patterns but strips the demo-specific pieces.

Constraints:
- Minimize changes to `src/aeo/simulate/` — another agent may still be polishing it.
- Honor CLAUDE.md §15 invariants (no business logic in `cli.py`, Pydantic at boundaries, paths as `Path`, etc.).

## Approach

Single-process Streamlit app under `src/aeo/web/streamlit/` that queries the existing SQLite DB and runs long async drivers in a worker thread. Reuses `docs/DEMO-PLAN.md` patterns verbatim where applicable.

### File layout

```
src/aeo/web/streamlit/
  app.py                  # entrypoint; sidebar nav; no auth
  runtime.py              # path helpers + get_session wrapper for views
  progress.py             # LogTailParser → ProgressEvent (per DEMO-PLAN §progress.py)
  worker.py               # run_in_worker_thread + WorkerResult (per DEMO-PLAN §audit_worker.py)
  cost.py                 # cost projection wrapping aeo.observe.budget.estimate_simple
  views/
    __init__.py
    runs.py               # All Runs list + drill-down (4 sub-tabs per run)
    trigger.py            # Three stacked trigger cards: crawl / audit / simulate
    resume.py             # Resume interrupted runs
    models.py             # Read-only models.yaml viewer + cost calculator widget
```

Skipped from DEMO-PLAN.md scaffolding: `auth.py`, `budget.py`, `prd_teasers.py`, `views/whats_next.py`, all of `demo/`, `infra/`, `Dockerfile`, `docker-entrypoint.sh`, `scripts/bake_demo_audits.py`.

### Page details

**Page 1: All Runs** (default landing)
- Query: `RunRow JOIN BusinessRow LEFT JOIN AuditRow LEFT JOIN (COUNT SimulationRow GROUP BY run_id)`. Left joins so in-flight / errored runs still appear.
- Columns: domain · vertical · started_at · status (audit done / crawl-only / errored) · audit score · sim count · cost_total_usd.
- Click row → drill-down with 4 sub-tabs:
  - **Crawl**: `pages_crawled`, `crawl_duration_ms`, antibot status, platform_id; table of `PageSnapshot` (url, title, status_code, rendered, token_count); expander shows markdown.
  - **Audit**: score band display, per-checker table from `CheckResultRow` (checker_id · status · points_earned/possible · finding count); expander shows `findings_json` per checker.
  - **Simulate**: count by model · grounded%; table of `SimulationRow` (query, model_id, citation count, cost_usd, latency_ms); expander shows `response_text` + citations. Empty state when no rows.
  - **Errors / Raw**: `RunRow.errors_json`, `config_snapshot_json`.

**Page 2: Run Pipeline**
Three stacked cards:
- **Crawl card**: form (URL + vertical + city + state) → cost preview ($0.00) → "Run crawl" → spawns `run_crawl()` in worker → live progress fragment.
- **Audit card**: same form → spawns `run_audit()` (full crawl + audit DAG) → live progress fragment.
- **Simulate card**: pick existing run_id from dropdown (domain mode) OR fresh URL form, plus model multiselect from `models.yaml` → real cost preview via `run_simulate(..., dry_run=True)` → "Run simulate" → spawns `run_simulate()`.

All trigger flows use:
- `uuid.uuid4().hex` for run_id, persisted to `st.query_params["run_id"]` (survives reruns/refresh per DEMO-PLAN.md line 79).
- `run_in_worker_thread(coro_factory, results, key=run_id)` from `worker.py`.
- `@st.fragment(run_every=1.0)` polling the structlog tail (`data/logs/{YYYY-MM-DD}.jsonl`) via `LogTailParser(run_id).parse_line()`.
- Status metrics for each phase (Crawl / Audit / Simulate).
- On completion, results dict at `st.session_state["run_results"][run_id]` flips from absent to `WorkerResult(value=...)` or `WorkerResult(error=...)`; fragment then renders inline detail (delegates to `views/runs.py:_render_run_detail`).

**Page 3: Resume**
- Query: runs where `RunRow` exists but no `AuditRow`, AND a checkpoint file exists at `checkpoint_path_for(run_id)`.
- Each row has "Resume" button → calls `resume_run(run_id=..., fetcher=ProductionFetcher.default())` in worker.

**Page 4: Models & Costs**
- Reads `config/models.yaml` via `aeo.simulate.models_config.load_models_config()`.
- Table: model_id · provider · api_model_id · cost_input_per_mtok · cost_output_per_mtok · grounding mode.
- Cost calculator: select queries (number input) × selected models (multiselect) → renders cost matrix using `cost.py:estimate_simulate_cost()` (which wraps `aeo.observe.budget.estimate_simple`).

### Existing functions to reuse

| Need | Existing function | File |
|---|---|---|
| Trigger crawl | `run_crawl(*, url, vertical, city, state, fetcher, ...)` | `src/aeo/orchestrate/driver.py:47` |
| Trigger audit | `run_audit(*, url, vertical, city, state, fetcher, ...)` | `src/aeo/orchestrate/driver.py:110` |
| Trigger simulate | `run_simulate(*, url \| domain, vertical, city, ...)` | `src/aeo/orchestrate/driver.py:212` |
| Resume from checkpoint | `resume_run(*, run_id, fetcher)` | `src/aeo/orchestrate/driver.py:178` |
| Production fetcher | `ProductionFetcher.default()` | `src/aeo/crawl/fetch.py` |
| DB session | `get_session()` (context manager) | `src/aeo/persist/db.py` |
| Models config | `load_models_config()` → `dict[str, ModelSpec]` | `src/aeo/simulate/models_config.py` |
| Cost estimator | `estimate_simple(query_count, models)` → `CostEstimate` | `src/aeo/observe/budget.py:64` |
| Checkpoint discovery | `checkpoint_path_for(run_id)` | `src/aeo/orchestrate/checkpoints.py:14` |
| Path helpers | `data_dir()`, `log_dir()`, `snapshot_dir()` | `src/aeo/paths.py` |

### Patterns to lift verbatim from `docs/DEMO-PLAN.md`

1. **`run_in_worker_thread`** (DEMO-PLAN lines 486–603) — copy the function shape into `worker.py`. **Convert `WorkerResult` from `@dataclass` to `pydantic.BaseModel`** to satisfy §15.7.
2. **`LogTailParser` + `ProgressEvent`** (DEMO-PLAN lines 366–481) — copy into `progress.py`. Extend `Phase` to include `SIMULATE`.
3. **`run_id` survival across reruns** — `st.query_params["run_id"]` write on trigger; read back on top of every page render.
4. **Done indicators** — `AuditRow.run_id == RunRow.id` join existence; for simulate, `SimulationRow.run_id == RunRow.id`.

### Makefile additions

Append to existing `Makefile`:

```make
.PHONY: ui ui-seed ui-clean

ui: ## Launch local Streamlit UI (AEO_ENV=dev)
	AEO_ENV=dev uv run streamlit run src/aeo/web/streamlit/app.py

ui-seed: ## Run a quick example audit so the UI has something to show
	AEO_ENV=dev uv run aeo audit --url https://example-plumber.com --vertical plumbing --city Austin --yes

ui-clean: ## Wipe local data dir (DB + snapshots + logs + checkpoints) — destructive
	rm -rf ./data/aeo.db ./data/snapshots ./data/logs ./data/checkpoints
```

### Dependency

Add to `pyproject.toml`:
```toml
[project.optional-dependencies]
ui = ["streamlit>=1.40"]
```
Install via `uv sync --extra ui`.

### Testing

| Test | File | Asserts |
|---|---|---|
| `LogTailParser` | `tests/unit/web/streamlit/test_progress.py` | parses crawl/audit/simulate structlog events into `ProgressEvent`; ignores other run_ids |
| `run_in_worker_thread` | `tests/unit/web/streamlit/test_worker.py` | success writes `WorkerResult(value=...)`; exception writes `WorkerResult(error=...)`; thread is daemon |
| Cost projection | `tests/unit/web/streamlit/test_cost.py` | `estimate_simulate_cost` returns Decimal; consistent with `estimate_simple` for same inputs |
| Module import integrity | `tests/integration/test_streamlit_imports.py` | each `views/*.py` imports cleanly with empty DB |

### Invariants honored (CLAUDE.md §15)

- §15.1 — UI imports drivers; **never modifies `cli.py`**.
- §15.4 — UI never calls `httpx` directly.
- §15.5 — UI never calls LLM SDKs directly; deferred to `simulate/models/*` via drivers.
- §15.6 — all DB access through `get_session()` + SQLAlchemy ORM.
- §15.7 — `WorkerResult`, `ProgressEvent`, view-layer DTOs are Pydantic v2 with `extra="forbid"`.
- §15.9 — all paths are `pathlib.Path`.
- §15.10 — all datetimes UTC.
- Stub guardrails — no `pass` / `...` bodies, no `NotImplementedError`.

## Files to create / modify

**Create:**
- `src/aeo/web/__init__.py`, `src/aeo/web/streamlit/__init__.py`, `src/aeo/web/streamlit/views/__init__.py`
- `src/aeo/web/streamlit/app.py`
- `src/aeo/web/streamlit/runtime.py`
- `src/aeo/web/streamlit/progress.py`
- `src/aeo/web/streamlit/worker.py`
- `src/aeo/web/streamlit/cost.py`
- `src/aeo/web/streamlit/views/runs.py`
- `src/aeo/web/streamlit/views/trigger.py`
- `src/aeo/web/streamlit/views/resume.py`
- `src/aeo/web/streamlit/views/models.py`
- `tests/unit/web/__init__.py`, `tests/unit/web/streamlit/__init__.py`
- `tests/unit/web/streamlit/test_progress.py`
- `tests/unit/web/streamlit/test_worker.py`
- `tests/unit/web/streamlit/test_cost.py`
- `tests/integration/test_streamlit_imports.py`

**Modify:**
- `Makefile` — append `ui`, `ui-seed`, `ui-clean` targets
- `pyproject.toml` — add `[project.optional-dependencies] ui = ["streamlit>=1.40"]`

**Untouched:**
- `src/aeo/simulate/` — parallel-agent territory
- `src/aeo/cli.py` — invariant §15.1
- `docs/DEMO-PLAN.md` — separate Cloud Run deployment plan

## Verification (end-to-end)

```bash
uv sync --extra ui
make ui                      # opens http://localhost:8501

make ui-seed                 # runs a crawl+audit; takes ~30s
# Refresh UI → All Runs shows 1 row → drill into Crawl/Audit tabs

# Trigger from UI: Run Pipeline → Audit card → URL → Run; progress ticks live.
# Resume: kill mid-flight, restart make ui, Resume page → click Resume → completes.
# Simulate: Run Pipeline → Simulate card → pick run_id → see cost preview → Run.
# Models & Costs page: table from models.yaml + calculator widget.

make check                   # lint + typecheck + tests + gitleaks all green
```
