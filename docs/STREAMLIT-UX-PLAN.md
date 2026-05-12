# Streamlit Dev UI — UX & Copy Overhaul

## Context

The Streamlit app at `src/aeo/web/streamlit/` is the platform's local dev/QA tool. It sits in front of all four shipped phases (Crawl → Audit → Simulate → Analyze) and is the entry point in `docs/QA-RUNBOOK.md`. Today it has four pages (All Runs, Run Pipeline, Resume, Models & Costs) with minimal copy:

- Trigger forms are four equal-weight stacked cards with no story (`Crawl`, `Audit`, `Simulate`, `Analyze`) — a new user has no idea which to click first, that they chain, that `simulate` auto-runs crawl+audit, or that `analyze` needs a prior `run_id`.
- Column headers are raw DB field names (`tokens_in`, `cost_usd`, `checker_id`).
- Hardcoded `$0.00` cost captions read as "missing data" rather than "this phase is free."
- Error messages are bare exception strings (`"Could not load models config: {exc}"`).
- Run IDs surface as naked 32-char hex with no copy affordance.
- Empty cards look identical to "this hasn't been run yet" and "this failed silently."

A new visitor — or the founder demoing a prospect URL to a partner — has no way to tell where to start, what each phase actually does, what a demo will cost upfront and at each stage, or what the results mean.

**This overhaul:** adds a guided "Demo a Prospect URL" stepper as the default landing surface, and polishes copy across all four existing pages so they read as power-user surfaces rather than abandoned ones. **Backend behavior is unchanged**; this is a UI/copy change only.

---

## Scope

**In:**
- New stepper page (`Demo a Prospect URL`) with three cost-gated commit points wrapping four visualized phases.
- Centralized copy module (`copy.py`) and glossary + error templates.
- Number/time/cost formatters (`format.py`).
- Reusable stepper component (`components/stepper.py`).
- Copy/UX polish across the four existing pages.
- Updates to `docs/QA-RUNBOOK.md` to point at the new demo flow as the primary smoke test.

**Out:**
- Backend / CLI / DAG / driver changes.
- New auth, multi-user, or hosted version (DEMO-PLAN.md territory).
- Remediate (Phase 5+) UI.
- Telemetry / analytics on demo runs.
- Visual redesign / theming beyond what Streamlit defaults give us.
- Restoring sidebar API-key entry — the in-flight working-tree diff already removes `keys.py`, and this design assumes `.env`-only credentials with a friendly "missing keys" banner.

---

## Decisions

### Confirmed with user

| Question | Choice | Why |
|---|---|---|
| Primary audience | Devs + light demo | Engineers QA-ing the platform stay dominant, but partner/founder demos work without hand-holding |
| Stepper shape | Smart 3-button (4 phases, 3 commits) | Audit is free, simulate is paid, analyze is paid — matches today's CLI behavior with no backend changes |
| Cost gate UX | Cost in the primary CTA label | One click, no modal. Cost is visible without indirection |

### Made by recommendation (no question asked)

- **Voice**: technical labels visible + plain-English `ⓘ` hovers. Two-tier so devs keep their vocabulary and demo viewers get translations without splitting the UI.
- **Run ID model**: two `run_id`s per demo session (one from `audit` Step 1, one from `simulate` Step 2 which auto-uses cached crawl/audit, reused by `analyze` Step 3). The UI bundles them via `st.session_state["demo"]` + URL params. No CLI/driver changes needed.
- **Centralized copy**: all user-facing strings live in `copy.py` so they're snapshot-testable and stop drifting across files.
- **Sidebar renames**: "Run Pipeline" → "Advanced Trigger", "All Runs" → "Run History", "Models & Costs" → "Models & Pricing".
- **Default route**: when `?page` is absent, land on the Demo page (was Run History).

---

## Sidebar / Information architecture

```
AEO Platform
local dev UI · phases 0–4

▸ Demo a Prospect URL    ← new (default landing)
  Run History            ← renamed from All Runs
  Advanced Trigger       ← renamed from Run Pipeline
  Resume                 ← kept, copy improved
  Models & Pricing       ← renamed from Models & Costs
─────────
DB · data/aeo.db
Log · 2026-05-12.jsonl
[ Open snapshots dir ]
```

- Each sidebar item has a one-line subtitle in a `st.help`-style affordance, defined in `copy.py::SIDEBAR_SUBTITLES`.
- The "DB" and "Log" footer lines are kept; we add a button to open the snapshots dir in Finder/Explorer.
- `?page` values are stable for refresh-safety: `demo`, `runs`, `trigger`, `resume`, `models`.

---

## The "Demo a Prospect URL" page (`views/demo.py`)

### Page header

```
Demo a prospect URL through AEO

One URL through Crawl → Audit → Simulate → Analyze,
with cost-gated decisions between phases.
```

### Stepper component

A horizontal stepper with four dots, rendered above the active step body:

| State | Glyph | Color |
|---|---|---|
| pending | ○ | grey |
| running | ◐ (animated) | blue |
| done | ● | green |
| failed | ✗ | red |

- Done dots are clickable to jump back and inspect that step's persisted result. Click does NOT re-run.
- Current dot is highlighted with a label underneath ("Step 1 of 4 — Crawl").
- Stepper component is reusable: takes a list of `(label, state)` tuples and a current-index integer; renders columns with custom Streamlit markup.

**Mapping commit-steps to dot states**: the design has 3 commit points but 4 phase dots. Step 1 advances both Crawl and Audit dots:

| Commit step | Phase dots during this step |
|---|---|
| Step 1 (Crawl & Audit) running | Crawl `◐` then `●`, then Audit `◐` then `●` (sub-progress visible as log events arrive) |
| Step 1 complete | Crawl `●`, Audit `●` |
| Step 2 (Simulate) running | Simulate `◐` |
| Step 2 complete | Simulate `●` |
| Step 3 (Analyze) running | Analyze `◐` |
| Step 3 complete | Analyze `●` |

### Step 1 — Crawl & Audit (free)

**Entry state**:
- Subtitle: *"We'll fetch the site (both no-JS and full-render), then score it against a 100-point rubric — robots.txt, llms.txt, schema.org, semantic HTML, and 6 more. No LLM calls, no cost."*
- Form fields:
  - `URL` — text input, placeholder `https://prospect-site.com`. Client-side validation (well-formed URL) gates the submit button.
  - `Vertical` — dropdown loaded from `config/verticals/*.yaml` filenames; default is the first alphabetical.
  - `City` — text input, placeholder `Austin`.
  - `State` — text input, placeholder `TX` (2-letter US state).
- Estimate caption: *"Takes ~30–60s · free"*
- Primary CTA: `▶ Run crawl + audit`
- Disabled if URL is missing/malformed; tooltip explains why.

**During run**:
- Stepper: Crawl is `◐ running`, others `○ pending`.
- Progress text streams from log tail: *"Fetching index page…"* → *"Found 12 pages…"* → *"Rendering page 3 of 12…"* → *"Running checker 4 of 10…"*.

**Result state**:
- Big score card: *"64 / 100 — Adequate"* with band color (Critical red / Poor orange / Adequate yellow / Strong green).
- Sub-line: *"audit completed in 47s · 12 pages crawled"*.
- **Top 3 findings** (sorted by points lost): each card has a severity icon, checker name, points lost (e.g. *"+15 if fixed"*), and a one-line "what to do" from the checker's `remediation_hint`.
- Expander: *"See all 10 checker results"* — full table by checker.
- Expander: *"Crawl summary"* — pages crawled, duration, antibot block warning, screenshot thumbnails if available.
- Expander: *"Business facts (ground truth)"* — pretty-printed JSON.
- **Footer banner**:
  - *"Audit complete — score 64 (Adequate). Spent $0.00."*
  - Primary CTA: `Continue to Simulate ▶`
  - Secondary: `Skip — view full results in Run History`
  - Tertiary: `Start a new demo` (clears `st.session_state["demo"]`).

### Step 2 — Simulate (paid, cost-gated)

**Entry state**:
- Subtitle: *"Render our query bank across LLMs with web grounding enabled. We watch what each model says about this prospect."*
- "Using cached crawl from {N} min ago" badge — shown when Step 2 sees a recent `CrawlRow` in the DB for this domain.
- Form fields:
  - `Models` — multiselect; defaults to all 4 configured; cost preview updates live as the user toggles.
  - Query count is fixed at config default (~20–50); displayed as read-only metric.
- **Missing-keys banner**: if any selected model's required env var is empty, show a yellow banner: *"Missing API keys for: {models}. Add them to `.env` and restart the app."*
- Cost preview metric: *"Projected cost: ~$3.20 — 20 queries × 4 models"*.
- Primary CTA: `▶ Run simulate ($3.20) · ~2 min`
- Secondary CTA: `Preview cost (dry-run, free)`.
- Budget footer: *"Budget today: $42.80 / $50.00 remaining"*. Cap exceeded → hard block with message.

**During run**:
- Per-model progress cards: *"Claude · 12 / 20 queries · $0.84 spent · 84% grounded"*

**Result state**:
- Headline metrics row: Total queries, Total cost, Total time, Avg grounded %.
- Per-model breakdown table: model | queries | cost | grounded % | citations | avg latency.
- Sample response inspector: dropdown to pick a `(query, model)` pair, shows the full response text, citations, tokens, cost, latency.
- Footer banner: *"Simulate complete — $3.18 spent across N queries."* Primary CTA: `Continue to Analyze ▶`.

### Step 3 — Analyze (paid, cost-gated)

**Entry state**:
- Subtitle: *"LLM-as-judge reads each simulation response and decides: did this business appear? Were competitors mentioned? Any factual hallucinations vs. the crawled ground truth?"*
- Judge sample-rate slider (5% – 100%, default from config).
- Cost preview metric: *"Projected cost: ~$0.80 — N judge calls × Claude judge"*.
- Primary CTA: `▶ Run analyze ($0.80) · ~1 min`

**Result state**:
- Headline metrics: Appeared %, Avg rank when appeared, Hallucinations detected, Judge cost.
- Citation type breakdown (heuristic vs. judge-verified) as a stacked bar.
- Top competitors ranked table.
- Hallucinations table: claim type | LLM said | ground truth | severity.
- Footer: *"Demo complete. Spent $3.98 across 2 runs."* Primary CTA: `Open in Run History →`.

### Cross-cutting state model

- `st.session_state["demo"]` holds a Pydantic `DemoSession` with `run_id_audit`, `run_id_sim`, current step, `started_at`, `total_cost_usd`, and the URL/vertical/city/state used.
- URL params mirror this: `?page=demo&step=N&run_audit=…&run_sim=…`. Refresh-safe.
- Failure on any step: that step's dot turns red, structured error card with *what happened / what to do*, retry button.
- "Start a new demo" clears `st.session_state["demo"]` and resets URL params.

### Footer (visible on every step)

- *"Demo session started 14:23 UTC · 3m 12s elapsed · spent $0.84 so far"*
- `run_audit · a1b2c3d4… [📋]` and `run_sim · e5f6g7h8… [📋]` (copy-to-clipboard).
- Link to today's log file path.

---

## Copy patterns (systemic)

### Voice
- Technical labels visible at the surface.
- Every piece of domain jargon has a one-line plain-English subtitle or `ⓘ` hover.
- No emoji as status icons. Use unicode glyphs from the stepper-state table.

### Glossary
- First-occurrence `ⓘ` popovers on: **audit**, **band**, **checker**, **grounding**, **hallucination**, **judge**, **matcher**, **run_id**, **score**, **simulate**, **vertical**.
- Definitions live in `copy.py::GLOSSARY` as a single dict.

### Errors
- Every error gets *what happened* + *what to do* lines.
- Templates live in `copy.py::ERRORS` keyed by exception type or condition.

### Empty states
- Each one explains *why* empty + has a button to the action that fills it.

### Cost surfaces
- Paid CTAs carry the cost in the label: `▶ Run simulate ($3.20)`.
- Secondary "Preview cost (dry-run, free)" button beside every paid CTA.
- Per-step footer: *"Spent so far: $0.84 · Budget remaining today: $42.80 / $50.00"*.

### Format helpers (`format.py`)
- `fmt_duration(seconds: float) -> str` → `"5.4s"`, `"1m 23s"`, `"2h 14m"`.
- `fmt_cost(value: Decimal) -> str` → `"$3.20"`.
- `fmt_cost_tiny(value: Decimal) -> str` → `"$0.0034"` for very small values.
- `fmt_count(n: int) -> str` → `"1,234"`.
- `fmt_run_id(uuid_hex: str) -> str` → `"a1b2c3d4…"`.
- `fmt_band(score: float) -> tuple[str, str]` → `("Adequate", "yellow")`.

---

## Existing pages — polish details

### Run History (was All Runs) — `views/runs.py`
- Page intro paragraph.
- Status icon legend at the top.
- Column header rename: `Started → "When"`, `Sims → "LLM queries"`, `Analyzed → "Judge calls"`, `Cost → "Total cost"`, `Score → "Audit score"`.
- "Part of demo session" badge for runs where the current session's `DemoSession` references this `run_id`.
- Drill-down tabs: each gets a one-line intro.
- Naked JSON dumps wrapped in expanders with descriptive titles.
- Metric values formatted via `format.py` (no more `5432 (ms)`).

### Advanced Trigger (was Run Pipeline) — `views/trigger.py`
- Page intro pointing at Demo for new users.
- Cost copy improvements (today's hardcoded `$0.00` captions clarified).
- Missing-keys banner reuse.

### Resume — `views/resume.py`
- Plain-English intro.
- "Last completed step" by phase name, not by DB field.

### Models & Pricing (was Models & Costs) — `views/models.py`
- Page intro.
- "How is cost projected?" expander showing the `estimate_simple` math.
- Table column rename: `input $/Mtok` → `Input ($/M tokens)`, etc.

---

## Implementation surfaces

### New files

| File | Purpose |
|---|---|
| `src/aeo/web/streamlit/views/demo.py` | The stepper page |
| `src/aeo/web/streamlit/copy.py` | All user-facing strings |
| `src/aeo/web/streamlit/format.py` | Number/time/cost/run_id formatters |
| `src/aeo/web/streamlit/components/stepper.py` | Reusable horizontal stepper |
| `src/aeo/web/streamlit/components/glossary.py` | Glossary popover component |
| `src/aeo/web/streamlit/components/cost_banner.py` | Budget-remaining / cap-exceeded banner |
| `src/aeo/web/streamlit/components/__init__.py` | Package marker |

### Changed files

| File | Change |
|---|---|
| `src/aeo/web/streamlit/app.py` | Sidebar entries renamed, new Demo route, default landing → `demo`, sidebar copy from `copy.SIDEBAR_*` |
| `src/aeo/web/streamlit/views/runs.py` | Intro copy, column header rename, status icon legend, JSON in expanders, demo-session badge, formatters applied |
| `src/aeo/web/streamlit/views/trigger.py` | Intro pointing at Demo, cost copy improvements, missing-keys banner reuse |
| `src/aeo/web/streamlit/views/resume.py` | Intro + last-completed-step rendering by phase name |
| `src/aeo/web/streamlit/views/models.py` | Intro + "How is cost projected?" expander + header rename |
| `docs/QA-RUNBOOK.md` | Demo-flow smoke test promoted to primary; per-phase kept as appendix |

### Implementation order (TDD-aware)

Per the project's TDD discipline:

1. **Foundations**: tests for `format.py` → implement; tests for `copy.py` → implement.
2. **Stepper component**: state-to-glyph mapping is unit-testable; Streamlit rendering kept thin.
3. **Glossary + cost banner components**: smoke import tests.
4. **Demo page skeleton**: integration import test; implement step by step.
5. **Wire into app**.
6. **Polish existing pages**.
7. **Update QA-RUNBOOK**.

### Tests

- `tests/unit/web/streamlit/test_format.py`
- `tests/unit/web/streamlit/test_copy.py`
- `tests/unit/web/streamlit/test_stepper.py`
- Extend `tests/integration/test_streamlit_imports.py` for `views.demo` and the `components` package.

---

## Verification (how to test end-to-end)

1. `pytest tests/unit/web/streamlit/ -v` — new tests pass.
2. `pytest tests/integration/test_streamlit_imports.py -v` — `views.demo` imports + has `render`.
3. Manual smoke per updated `docs/QA-RUNBOOK.md`:
   - `make ui-seed` then `make ui`.
   - Default landing is the **Demo a Prospect URL** page.
   - Walk Steps 1 → 2 → 3 with a prospect URL.
   - Refresh mid-step; URL params preserve state.
   - Click `Run History` → verify "demo session" badge.

---

## Open questions / future work

- **Cross-tab session persistence**: today's `st.session_state` is per-browser-tab. Out of scope.
- **Shared run_id across phases**: would require plumbing `--run-id` through audit/simulate/analyze CLI commands. Deferred.
- **Glossary popovers**: `st.popover` is the target; fall back to `st.info` callouts if ergonomics struggle.

## Risks

- **Polish expanding beyond spec**. Mitigation: every change traces back to a section here.
- **Streamlit's stepper ergonomics**: no native stepper; built from `st.columns` + state. Fallback: simple "Step N of 4" header.
- **String drift between QA-RUNBOOK and `copy.py`**: runbook references `copy.py` keys.
- **Per-model progress streams**: today's parser handles a fixed set of events. New per-model cards may require additional log events from `simulate/runner.py`.

---

## Git hygiene

Per memory: never stash or alter git state; other agents may be working in parallel; prefer over-committing to discarding. Each major step (foundations, stepper, demo page, polish, QA-RUNBOOK) gets its own commit. No `git stash`, no `git reset --hard`.

The in-flight working-tree changes (deletion of `keys.py`, modifications to `app.py` and tests) are a pre-condition for this overhaul — they shift the design to `.env`-only credentials.
