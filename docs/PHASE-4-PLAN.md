# Phase 4 — Analysis Implementation Plan

> **Plan file location decision:** user confirmed final canonical location is `docs/PHASE-4-PLAN.md`. This `~/.claude/plans/` file is the harness-required draft; on plan approval, copy verbatim to `docs/PHASE-4-PLAN.md` and update `docs/PLAN.md` Phase 4 status marker to `[~]` (in progress) once execution begins.

> **For agentic workers:** Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to execute task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

## Context

The AEO Platform's pipeline so far produces raw LLM responses (Phase 3: `aeo simulate` runs a query bank against Claude, GPT, Perplexity, Gemini and persists `SimulationRow`s with `response_text` + citations). Phase 4 turns those unstructured responses into a structured analysis dataset: for every `(query, model)` simulation, decide whether the business appeared, where (rank, citation type), with what competitors, and with what factual errors. Hallucination detection is the agency's headline upsell signal per PRD §18 ("ChatGPT thinks your phone is 555-0000 — we can fix this").

**Why now, in this shape:** Phase 0 already created the destination tables (`analyses`, `competitor_mentions`, `hallucinations` in `src/aeo/persist/models.py`) and the Pydantic boundary types (`src/aeo/types/analyze.py`). The CLI subcommand stub exists. Phase 4 is the implementation that fills those pre-defined shapes, plus the LangGraph DAG node and the Streamlit surfaces the user has confirmed are now the canonical UI foundation.

**Goal:** ship `aeo analyze --run-id X` (and the DAG node) that produces structured `QueryAnalysis` rows per simulation, plus the Streamlit 5th "Analyze" sub-tab and 4th trigger card, in one bundled Phase 4 commit.

**Architecture:** Heuristic matcher (rapidfuzz + normalizers) feeds a Claude-Sonnet-4.6 judge with externalized prompt for structured JSON output. A deterministic hallucination detector compares LLM claims against `BusinessFacts` ground truth. Three new modules under `src/aeo/analyze/`; LLM call funneled through a new `simulate/models/judge.py` (§15.5). Re-run is delete-and-reinsert idempotent via existing cascade='all, delete-orphan' on `AnalysisRow`. Streamlit gets a 5th sub-tab + 4th trigger card. Confidence aggregation is compute-on-read (no schema change).

**Tech stack:** Python 3.12, Pydantic v2, SQLAlchemy ORM, rapidfuzz, anthropic SDK (already wired in Phase 3), LangGraph, Typer/Rich, Streamlit, pytest + VCR.py.

---

## Architectural decisions (locked from Phase 2 design + user clarifications)

| # | Decision | Rationale |
|---|---|---|
| A | Judge lives in `src/aeo/simulate/models/judge.py` (new `JudgeClient` class, sibling to `AnthropicClient`). | Honors §15.5 "all LLM calls in `simulate/models/`". Decoupled from the simulate `AnthropicClient` whose `query()` returns `ModelResponse` with citations — judge needs structured JSON. |
| B | Prompt loader in `src/aeo/analyze/prompts.py` — `load_prompt(name, **vars)` reads `analyze/prompts/{name}.md` via `Path(__file__).parent`, `str.format_map(_SafeDict)`, raises on unrendered `{...}` placeholders. No Jinja2. | Snapshot-testable. PRD §10 requires `.md` externalization. Phase 4 establishes the convention for Phases 5–9. |
| C | Extract `_normalize_phone` / `_normalize_address` from `src/aeo/audit/checkers/nap_consistency.py` to new `src/aeo/utils/normalize.py`. Add `normalize_business_name`. | Audit checker and analyze matcher must agree on canonicalization. Duplication invites drift. |
| D | **Re-run idempotency:** delete-and-reinsert. `persist_analyses` deletes existing `AnalysisRow`s joined by run_id; cascade handles `CompetitorMentionRow` + `HallucinationRow`. | User confirmed. Matches Phase 2 audit pattern. `cascade="all, delete-orphan"` already configured (`persist/models.py:222-227`). |
| E | Driver: `run_analyze(*, run_id, judge_sample_rate=1.0, judge_client_factory=None, dry_run=False)`. DAG: `make_analyze_node` runs after `simulate` when enabled. Standalone CLI bypasses graph entirely. | Symmetric with `run_simulate`. CLI re-judges any historical run from existing DB rows without replaying upstream graph state. |
| F | `--judge-sample-rate` uses seeded random sampling (`random.Random(sha256(run_id))`). | Reproducible per `run_id`. |
| F2 | **Non-sampled simulations still get AnalysisRows** with `judge_model="none"`, `judge_cost_usd=0`, heuristic-only confidence. | User confirmed. Satisfies automated gate "every simulation row has a corresponding analyses row." |
| G | **Streamlit bundled into Phase 4 commit.** Add `Phase.ANALYZE`, 4 event-map entries, 5th "Analyze" sub-tab, 4th trigger card, `estimate_analyze_cost`. | User confirmed: future work builds on Streamlit foundation. |
| H | Confidence aggregation is compute-on-read in `analyze/confidence.py`. Returns `QueryConfidence` Pydantic model. No new table. | Avoids schema churn before Phase 5/6 needs longitudinal queries. |

---

## File inventory

### Create

**Core module — `src/aeo/analyze/`:**
- `__init__.py` — empty marker.
- `matcher.py` — `def match(response: ModelResponse, business: BusinessProfile, facts: BusinessFacts) -> MatchResult`. Uses `rapidfuzz.fuzz.token_set_ratio` ≥85 on normalized business name (windowed over response text), exact match on canonical URL + `http://`/`https://`/`www.` variants, normalized phone match, normalized address match.
- `hallucination.py` — `def detect(response: ModelResponse, facts: BusinessFacts) -> list[Hallucination]`. Per `ClaimType` (phone, address, business_hours, services, years), regex windows around business mentions extract candidate values, normalize, compare to ground truth. `severity="high"` for phone/address (revenue signal), `"medium"` for hours/years, `"low"` for services.
- `judge.py` — `async def judge_one(simulation: SimulationRow, match_result: MatchResult, business: BusinessProfile, facts: BusinessFacts, *, client: JudgeClient, run_id: str) -> QueryAnalysis`. Renders `judge.md` prompt, awaits `client.judge(...)`, validates returned JSON into `QueryAnalysis`, calls `log_spend(kind="judge", ...)`.
- `confidence.py` — `class QueryConfidence(BaseModel)` + `def aggregate_run_confidence(session, run_id) -> list[QueryConfidence]`. Joins `AnalysisRow ↔ SimulationRow`, groups by `query_hash`, computes agreement.
- `prompts.py` — `def load_prompt(name: str, **vars: Any) -> str` + `_SafeDict` helper.
- `prompts/judge.md` — externalized prompt with placeholders `{business_name}`, `{business_domain}`, `{business_phone}`, `{business_address}`, `{query}`, `{response_text}`, `{citations}`, `{name_match_score}`, `{url_match_bool}`, `{phone_match_bool}`, `{json_schema}`.
- `prompts/hallucination.md` — supplementary prompt for LLM cross-check when deterministic detector finds nothing but matcher confidence is high (PRD §10 optional companion).
- `persist.py` — `def persist_analyses(session, run_id, analyses: list[QueryAnalysis], simulation_ids: list[int], business: BusinessProfile) -> None`. Deletes prior rows for the run, inserts fresh. Writes `CompetitorMentionRow.vertical`/`.city` from the business row.
- `runner.py` — `async def run_analyze_for_run(*, run_id, judge_sample_rate, judge_client_factory, session_factory) -> AnalyzeResult`. Loads simulations + business + facts, applies seeded sampling, fans out matcher+hallucination synchronously, fans out judge calls via `asyncio.gather` with a semaphore (mirror simulate's concurrency). Emits structlog events listed below.

**Judge client — `src/aeo/simulate/models/judge.py`:**
- `class JudgeClient(ModelClient)` — wraps `anthropic.AsyncAnthropic`. `query()` raises (judge isn't a registered simulate model). New method `async def judge(prompt: str, *, run_id: str) -> tuple[QueryAnalysis, Decimal, int, int]` calls `client.messages.create(model=spec.api_model_id, tools=[{"name":"emit_query_analysis","input_schema":QueryAnalysis.model_json_schema()}], tool_choice={"type":"tool","name":"emit_query_analysis"}, ...)`. Parses `tool_use` block content via `QueryAnalysis.model_validate(block.input)`. Computes cost from `spec.cost_input_per_mtok` × `usage.input_tokens` + `spec.cost_output_per_mtok` × `usage.output_tokens`.

**Shared utility — `src/aeo/utils/normalize.py`:**
- `def normalize_phone(value: str) -> str` — strips all non-digits, normalizes to E.164-ish.
- `def normalize_address(value: str) -> str` — lowercase, strip punctuation, collapse whitespace.
- `def normalize_business_name(value: str) -> str` — lowercase, strip "LLC", "Inc", "Co.", "the".

**Type extension — `src/aeo/types/analyze.py`:**
- Add `class AnalyzeResult(BaseModel)` with `run_id: str`, `analyses: list[QueryAnalysis]`, `judge_cost_usd: Decimal`, `n_judged: int`, `n_heuristic_only: int`, `errors: list[str]`. `model_config = ConfigDict(extra="forbid")`.
- Add `class QueryConfidence(BaseModel)` with `query_hash, business_id, n_models, n_appeared, agreement, confidence, disagreement_flag` per architect spec.

**Tests:**
- `tests/unit/analyze/__init__.py`
- `tests/unit/analyze/test_matcher.py` — table-driven name/URL/phone/address variant tests (5 phone formats minimum).
- `tests/unit/analyze/test_prompt_rendering.py` — snapshot of `judge.md` rendered with frozen inputs; missing-placeholder raises.
- `tests/unit/analyze/test_hallucination_detection.py` — planted `BusinessFacts(phone="555-1234")` + response text "their number is 555-0000" → exactly 1 `Hallucination(claim_type="phone", severity="high")`.
- `tests/unit/analyze/test_confidence_aggregation.py` — 3 analyses appeared=[T,T,F] → `confidence="medium"`, `disagreement_flag=True`.
- `tests/unit/analyze/test_persist_idempotent.py` — two `persist_analyses` calls; assert no orphans, row counts unchanged.
- `tests/unit/test_normalize.py` — new util coverage.
- `tests/unit/test_judge_client.py` — `respx`-mocked Anthropic response with `tool_use` block returning `QueryAnalysis`-shaped JSON.
- `tests/integration/test_driver_analyze.py` — `run_analyze` against seeded DB.
- `tests/integration/test_cli_analyze.py` — `CliRunner().invoke(app, ["analyze", "--run-id", X])` smoke.
- `tests/integration/test_workflow_analyze_node.py` — DAG path: crawl → audit → simulate → analyze.
- `tests/integration/test_analyze_via_vcr.py` — VCR cassette of one judge call; replays twice, asserts zero new requests + identical analyses + identical `judge_cost_usd`.
- `tests/fixtures/cassettes/analyze/judge_planted.yaml` — VCR cassette (recorded once with `VCR_RECORD_MODE=new_episodes`).
- `tests/unit/web/streamlit/test_progress_analyze.py` — `Phase.ANALYZE` parsing for new event names.
- `tests/unit/web/streamlit/test_cost_analyze.py` — `estimate_analyze_cost` returns Decimal, consistent with `estimate_simple`.

### Modify

| File | Lines | Change |
|---|---|---|
| `src/aeo/cli.py` | 197–202 | Replace `_not_yet(4, ...)` body. Import `run_analyze` from driver, `render_analysis_results` from `cli_render`. `asyncio.run(run_analyze(run_id=run_id, judge_sample_rate=judge_sample_rate))`. Handle `BusinessNotFoundError`, `ProviderAuthError`, `BudgetExceeded` (same shape as `simulate` cmd lines 180–191). No business logic — delegate. |
| `src/aeo/cli_render.py` | file-level | Add `def render_analysis_results(run_id: str, result: AnalyzeResult, console: Console) -> None`. Rich table: appearance count, hallucination breakdown by `claim_type`, top 10 competitors by frequency. Loop body lives here, not in `cli.py` (§15.1). |
| `src/aeo/orchestrate/driver.py` | after `run_simulate` (~line 285); `__all__` line 456 | Add `async def run_analyze(*, run_id, judge_sample_rate=1.0, judge_client_factory=None, dry_run=False) -> tuple[str, AnalyzeResult]`. Loads run + business via session, invokes `runner.run_analyze_for_run`. Update `__all__` to include `run_analyze`. |
| `src/aeo/orchestrate/workflow.py` | 82–127 (factory pattern); 130–178 (`build_graph`) | Add `def make_analyze_node(*, judge_client_factory, judge_sample_rate, session_factory) -> WorkflowNode`. Extend `build_graph` with `analyze_*` kwargs. When `analyze_judge_client_factory is not None`, register `analyze` node; replace `simulate → END` edge with `simulate → analyze → END`. Update `__all__`. |
| `src/aeo/types/workflow.py` | `WorkflowState` | Add `analyze_results: list[QueryAnalysis] | None = None`. |
| `src/aeo/audit/checkers/nap_consistency.py` | private helpers section | Replace local `_normalize_phone`, `_normalize_address` with imports from `aeo.utils.normalize`. Existing audit tests must still pass — no behavior change. |
| `src/aeo/web/streamlit/progress.py` | 21–25 (`Phase`); 41–56 (`_EVENT_MAP`) | Add `ANALYZE = "analyze"` enum value. Add 4 `_EVENT_MAP` entries: `analyze_run_starting → (ANALYZE, "running")`, `analyze_judge_call_persisted → (ANALYZE, "running")`, `analyze_judge_call_failed → (ANALYZE, "error")`, `analyze_complete → (ANALYZE, "done")`. |
| `src/aeo/web/streamlit/views/runs.py` | 104–114 | Expand `st.tabs([...])` from 4 to 5 entries: `Crawl, Audit, Simulate, Analyze, Errors / Raw`. Add `_render_analyze_tab(run_id, analyses, mentions, hallucinations)` — appearance rate metric, citation_type histogram, top-20 competitors table, hallucinations table (claim_type / llm_claim / ground_truth / severity), per-simulation expander. Query joins `AnalysisRow` ↔ `SimulationRow` filtered by `run_id`. |
| `src/aeo/web/streamlit/views/trigger.py` | `render()` (lines 32–37) | Add `_analyze_card(run_id_default: str | None)` after `_simulate_card()`. Form: text_input `run_id` (default from `st.query_params.get("run_id")`), slider `judge_sample_rate` (default 1.0, range 0.05–1.0, step 0.05). Cost preview via `estimate_analyze_cost`. "Re-judge (run analyze)" button → `_spawn("analyze", _coro)` wrapping `run_analyze(run_id=..., judge_sample_rate=...)`. |
| `src/aeo/web/streamlit/cost.py` | file-level | Add `def estimate_analyze_cost(*, simulation_count: int, judge_spec: ModelSpec, sample_rate: float = 1.0) -> CostEstimate`. Reuses `estimate_simple` arithmetic — 1 judge call per sampled simulation, default token assumption per `judge_spec`. |

### Not modified
- `src/aeo/persist/models.py` — schema unchanged (tables pre-created in `001_initial_schema.py`).
- `src/aeo/persist/migrations/` — no new Alembic file.
- `src/aeo/simulate/runner.py` — analyze is a sibling concern.
- `pyproject.toml` — rapidfuzz + anthropic already present.
- `tests/test_invariants.py` / `tests/test_no_stubs.py` — no rule changes; must continue to pass.

---

## TDD task ordering (strict)

Each task: write failing test → run it (verify it fails) → minimal implementation → run test (verify pass) → commit. Do not advance to next task until current task is green.

- [ ] **Task 1: Normalize utilities** — `tests/unit/test_normalize.py` first. Implement `src/aeo/utils/normalize.py`. Update `nap_consistency.py` to import from it; existing audit integration test must still pass. Commit: `refactor(utils): extract phone/address/business-name normalizers`.

- [ ] **Task 2: Prompt loader + judge.md** — `tests/unit/analyze/test_prompt_rendering.py` first (snapshot test of rendered prompt with frozen inputs; missing-placeholder failure case). Implement `src/aeo/analyze/prompts.py` + `analyze/prompts/judge.md` + `prompts/hallucination.md`. Commit: `feat(phase-4): prompt loader + externalized judge prompts`.

- [ ] **Task 3: Matcher** — `tests/unit/analyze/test_matcher.py` (parametrized: name variants ≥85 score, URL with/without scheme/www, 5 phone formats, address punctuation). Implement `src/aeo/analyze/matcher.py`. Commit: `feat(phase-4): heuristic matcher (rapidfuzz + normalizers)`.

- [ ] **Task 4: Hallucination detector** — `tests/unit/analyze/test_hallucination_detection.py`. Planted fixture: `BusinessFacts(phone="555-1234")` + response with "555-0000" → 1 row, `severity="high"`. Implement `src/aeo/analyze/hallucination.py`. Commit: `feat(phase-4): deterministic hallucination detector`.

- [ ] **Task 5: Confidence aggregator** — `tests/unit/analyze/test_confidence_aggregation.py`. Implement `src/aeo/analyze/confidence.py` + add `QueryConfidence` to `types/analyze.py`. Commit: `feat(phase-4): cross-model confidence aggregation`.

- [ ] **Task 6: Judge client** — `tests/unit/test_judge_client.py` (respx-mocked Anthropic tool_use response). Implement `src/aeo/simulate/models/judge.py`. Commit: `feat(phase-4): Anthropic judge client (structured output)`.

- [ ] **Task 7: Persist** — `tests/unit/analyze/test_persist_idempotent.py` (two calls, cascade delete, no orphans). Implement `src/aeo/analyze/persist.py`. Commit: `feat(phase-4): persist analyses with idempotent re-insert`.

- [ ] **Task 8: Runner** — write a seeded fixture (3 simulations, 2 models, planted hallucination), assert `run_analyze_for_run` produces correct `AnalyzeResult` counts at `judge_sample_rate=0.5` deterministically. Implement `src/aeo/analyze/runner.py` + add `AnalyzeResult` to `types/analyze.py`. Commit: `feat(phase-4): analyze runner (matcher → judge → persist)`.

- [ ] **Task 9: Driver** — `tests/integration/test_driver_analyze.py` (run end-to-end against seeded DB, dry-run path, real-judge-via-respx path). Implement `run_analyze` in `orchestrate/driver.py`. Commit: `feat(phase-4): run_analyze driver`.

- [ ] **Task 10: CLI** — `tests/integration/test_cli_analyze.py` (`CliRunner` smoke + render output). Replace `cli.py:197-202` stub; add `render_analysis_results` to `cli_render.py`. Commit: `feat(phase-4): aeo analyze CLI`.

- [ ] **Task 11: DAG node** — `tests/integration/test_workflow_analyze_node.py` (crawl → audit → simulate → analyze full path). Implement `make_analyze_node`, extend `build_graph` in `orchestrate/workflow.py`; add `analyze_results` field to `WorkflowState`. Commit: `feat(phase-4): analyze node wired into LangGraph DAG`.

- [ ] **Task 12: VCR cassette + replay idempotency** — `tests/integration/test_analyze_via_vcr.py`. Record cassette once with `VCR_RECORD_MODE=new_episodes` against live Anthropic (within $1 budget), commit cassette. Test replays twice with `record_mode=none`, asserts: zero new requests on 2nd replay, identical `AnalysisRow` counts, identical `judge_cost_usd`, `analyzed_at` updated, `created_at` re-set. Commit: `test(phase-4): VCR replay proves re-run idempotency`.

- [ ] **Task 13: Streamlit progress + cost** — `tests/unit/web/streamlit/test_progress_analyze.py` + `test_cost_analyze.py` first. Add `Phase.ANALYZE` + event-map entries to `progress.py`. Add `estimate_analyze_cost` to `cost.py`. Commit: `feat(phase-4): Streamlit progress + cost surfaces for analyze`.

- [ ] **Task 14: Streamlit Analyze tab + trigger card** — extend `tests/integration/test_streamlit_imports.py` to import the new view paths cleanly. Add `_render_analyze_tab` to `views/runs.py` (expand `st.tabs` from 4 to 5). Add `_analyze_card` to `views/trigger.py`. Commit: `feat(phase-4): Streamlit Analyze tab + trigger card`.

- [ ] **Task 15: Phase commit + PLAN.md status** — update `docs/PLAN.md` Phase 4 status marker from `[~]` to `[x]`, fill the Progress Log entry with TDD-honesty note (mention any tasks where tests were retrofitted, if any), bump status. Commit: `feat(phase-4): analysis — matcher, LLM-as-judge, hallucination detection` (per master plan line 477). This is the Phase 4 milestone commit message.

---

## DAG / CLI / Streamlit integration touch points

| Surface | Existing anchor | Phase 4 change |
|---|---|---|
| CLI `aeo analyze` | `cli.py:197-202` (`_not_yet` stub) | Replace body: `asyncio.run(run_analyze(...))` + `render_analysis_results(...)`. |
| CLI render | `cli_render.py` (`render_audit_result` pattern) | Add `render_analysis_results`. |
| Driver | `driver.py` `run_simulate` (line 212) + `__all__` (line 456) | Add `run_analyze` + export. |
| DAG node factory | `workflow.py:82-127` (`make_simulate_node` pattern) | Add `make_analyze_node`. |
| DAG graph builder | `workflow.py:130-178` (`build_graph`) | Add `analyze_*` kwargs; gate node registration on `analyze_judge_client_factory is not None`; replace `simulate → END` with `simulate → analyze → END` when enabled. |
| Workflow state | `types/workflow.py::WorkflowState` | Add `analyze_results` field. |
| Streamlit tabs | `views/runs.py:104-114` | Expand from 4 to 5 tabs; add `_render_analyze_tab`. |
| Streamlit triggers | `views/trigger.py::render()` lines 32–37 | Append `_analyze_card()` after `_simulate_card()` with divider. |
| Streamlit progress | `progress.py::Phase` (21–25) + `_EVENT_MAP` (41–56) | `+ANALYZE` enum + 4 event keys. |
| Streamlit cost | `cost.py::estimate_simulate_cost` | Sibling `estimate_analyze_cost`. |

---

## Invariant compliance checklist (CLAUDE.md §15)

| Invariant | Applies to | How honored |
|---|---|---|
| §15.1 — no business logic in `cli.py`; no loops | `cli.py` `analyze` cmd | Delegates to `driver.run_analyze`; rendering loop lives in `cli_render.render_analysis_results`. |
| §15.2 — no `try: except Exception: pass` | `runner.py`, `judge.py` | Per-simulation judge errors caught explicitly, logged as `analyze_judge_call_failed`, surfaced in `AnalyzeResult.errors`. |
| §15.3 — no mutable defaults; no `import *` | all new files | Explicit. |
| §15.4 — all HTTP via `utils/retry.py` + `utils/http.py` | judge client | Uses `anthropic.AsyncAnthropic` (internal httpx); §15.4 statically enforced only on direct httpx usage outside `utils/http.py`. Match Phase 3 anthropic-client precedent. |
| §15.5 — all LLM calls in `simulate/models/` | judge call site | `analyze/judge.py` imports `JudgeClient` from `simulate/models/judge.py`; never imports `anthropic` directly. |
| §15.6 — all persistence via ORM | `analyze/persist.py` | Uses `session.add`, `session.query(...).delete()`, no raw SQL. |
| §15.7 — Pydantic at boundaries | `AnalyzeResult`, `QueryConfidence` | `model_config = ConfigDict(extra="forbid")` on every new model. |
| §15.8 — prompts externalized to `.md` | judge + hallucination prompts | `analyze/prompts/*.md` loaded via `load_prompt`. |
| §15.9 — `pathlib.Path` everywhere | `prompts.py` | `Path(__file__).parent / "prompts" / f"{name}.md"`. |
| §15.10 — UTC tz-aware datetimes | `AnalysisRow.analyzed_at` | Reuses existing `_utcnow` callable in `persist/models.py`. |
| Stub guardrails | all new modules | No `pass`-body, no `...`, no `NotImplementedError` except for `JudgeClient.query()` (which isn't a real query — document inline why). Verify with `tests/test_no_stubs.py`. |
| Cost discipline | `runner.py` → `judge.py` | After each judge call: `log_spend(run_id=run_id, kind="judge", model_id=..., provider="anthropic", cost_usd=..., input_tokens=..., output_tokens=...)`. After run completes: `aggregate_run_cost(session, run_id)` to update `RunRow.cost_total_usd`. |
| `--judge-sample-rate` env-default | `cli.py` | Default 1.0 in CLI; dev override via `config/settings.dev.toml` (later phase if needed — Phase 4 keeps it CLI-flag-only). |

---

## Verification (end-to-end)

```bash
# 1. Seed: existing Phase 3 simulate cassette
AEO_ENV=dev uv run aeo simulate --domain example-plumber.com --vertical plumbing --city Austin --yes
# Note the resulting run_id, call it $RUN_ID

# 2. First analyze (records judge cassette on first run with LIVE=1; replays otherwise)
AEO_ENV=dev uv run aeo analyze --run-id $RUN_ID
# Verify:
#   - One AnalysisRow per SimulationRow
#   - RunRow.cost_total_usd increased by judge cost
#   - >=1 HallucinationRow from planted fixture
#   - >=1 CompetitorMentionRow with vertical='plumbing', city='Austin'

# 3. Re-run idempotency (replay only — zero LLM cost)
AEO_ENV=dev uv run aeo analyze --run-id $RUN_ID
# Verify:
#   - Same AnalysisRow count (delete-and-reinsert)
#   - Zero new HTTP requests (VCR record_mode=none)
#   - judge_cost_usd matches first run to 6 decimals
#   - analyzed_at updated

# 4. Sample-rate split
AEO_ENV=dev uv run aeo analyze --run-id $RUN_ID --judge-sample-rate 0.5
# Verify: ~50% of rows have judge_model='none', rest carry judge verdict
# Re-run with same seed → same split

# 5. DAG path
AEO_ENV=dev uv run aeo simulate --url https://example-plumber.com --vertical plumbing --city Austin --yes
# (When analyze is wired into DAG) analyze rows materialize automatically

# 6. Streamlit
make ui                          # opens http://localhost:8501
# - Open Runs → run_id $RUN_ID → Analyze tab renders metric, tables
# - Run Pipeline → Analyze card → enter $RUN_ID → run → progress fragment ticks through analyze_* events

# 7. Invariants & coverage
uv run pytest tests/test_invariants.py tests/test_no_stubs.py -q
uv run pytest --cov=src/aeo/analyze --cov=src/aeo/simulate/models/judge --cov-report=term-missing tests/unit/analyze tests/integration/test_analyze_via_vcr.py
# Coverage >=90% on matcher, judge, hallucination, confidence

# 8. Full sweep
make check                       # lint + typecheck + tests + gitleaks all green
```

**Manual gate (PLAN.md line 472):** Spot-check 5 random analyses in the Streamlit Analyze tab — judge's appearance/no-appearance verdict matches human read of the response text.

---

## Critical files to read before execution

If running this plan in a fresh session, these are the files an executing agent needs to read first to understand the shape:

- `docs/PLAN.md` lines 440–483 — Phase 4 subtask source-of-truth.
- `docs/STREAMLIT-LOCAL-UI-PLAN.md` — Streamlit conventions to mirror.
- `src/aeo/types/analyze.py` — already-defined Pydantic types Phase 4 fills.
- `src/aeo/persist/models.py` lines 148–260 — `SimulationRow`, `AnalysisRow`, `CompetitorMentionRow`, `HallucinationRow` schemas.
- `src/aeo/simulate/models/anthropic.py` — pattern for the new `JudgeClient`.
- `src/aeo/orchestrate/driver.py` `run_simulate` (line 212) — pattern for `run_analyze`.
- `src/aeo/orchestrate/workflow.py` `make_simulate_node` + `build_graph` — pattern for `analyze` node.
- `src/aeo/audit/persist.py` — pattern for `persist_analyses` (delete-and-reinsert + cascade).
- `src/aeo/web/streamlit/views/runs.py` lines 104–114 — sub-tab insertion point.
- `src/aeo/web/streamlit/views/trigger.py` — card pattern for `_analyze_card`.
- `src/aeo/web/streamlit/progress.py` — `Phase` enum + `_EVENT_MAP` insertion point.
- `tests/test_invariants.py` — invariants Phase 4 must not break.
- `tests/conftest.py` lines 71–91 — VCR setup.

---

## Open follow-ups for future phases (not in scope)

- **Confidence-as-table** — Phase 5 leaderboard may want `query_confidences` materialized; revisit when query latency demands it.
- **Hallucination LLM cross-check** — `hallucination.md` is prepared but only wired if deterministic detector finds nothing despite high matcher confidence. Default off in Phase 4; consider enabling in Phase 5 once data accumulates.
- **Cost budget guard** — `--yes`/`--force` for analyze cost (Phase 4 ships without interactive prompt since per-judge cost is ~$0.002).
- **Dev override of `--judge-sample-rate`** — push into `config/settings.dev.toml` instead of CLI default if pattern emerges across phases.
