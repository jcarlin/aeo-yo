# aeo

Agentic Engine Optimization platform — audits SMB websites for visibility in LLM-driven search, simulates queries across Claude/GPT/Perplexity/Gemini, generates deploy-ready remediation assets, and produces sales-grade PDF reports.

## Architecture at a glance

A 7-node LangGraph DAG. Every node is a pure module, every edge is a Pydantic contract, every artifact is snapshotted to disk before its DB row commits.

```mermaid
%%{init: {'theme':'dark','flowchart':{'curve':'basis'}}}%%
graph LR
    classDef phase fill:#0b1220,stroke:#20c8f0,stroke-width:1.5px,color:#e6f7ff;
    classDef done fill:#0a2a1a,stroke:#20c878,stroke-width:1.5px,color:#d6ffe8;
    classDef next fill:#241407,stroke:#ff6b35,stroke-width:1.5px,color:#ffe4d1;
    classDef persist fill:#1a0f2e,stroke:#8c5cff,stroke-width:1.5px,color:#ece1ff;

    CLI([aeo CLI]):::done
    ORCH([LangGraph<br/>+ checkpoint]):::done
    C[crawl]:::next
    A[audit · 100 pts]:::phase
    S[simulate · 4 LLMs]:::phase
    AN[analyze]:::phase
    I[intel]:::phase
    R[remediate · 6 assets]:::phase
    RP[report · PDF]:::phase
    DB[(SQLite<br/>11 tables)]:::persist
    FS[(snapshots/)]:::persist

    CLI --> ORCH --> C --> A --> S --> AN --> I --> R --> RP
    C & S & AN -.snapshot.-> FS
    C & A & S & AN & I & R & RP -.row.-> DB
    DB -.checkpoint.-> ORCH
```

| Doc | What it is |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Engineer's one-page tour — 6 Mermaid diagrams, the pipeline, the data flow, the invariants. |
| [`docs/AGENCY-NARRATIVE.md`](docs/AGENCY-NARRATIVE.md) | The same engine told as a field-sales motion. Elevator pitch + economics. |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phase 0–9 status board. Where the build is right now. |
| [`docs/PLAN.md`](docs/PLAN.md) | Long-form implementation plan with subtasks and gates. |
| [`AEO-Platform-PRD.md`](AEO-Platform-PRD.md) | The spec. Load-bearing. |
| [`CLAUDE.md`](CLAUDE.md) | Engineering invariants. The non-negotiable ten. |

## Bootstrap

Requires:
- macOS or Linux
- Python 3.12+ (uv will install if needed)
- [`uv`](https://docs.astral.sh/uv/) 0.7+
- [`gitleaks`](https://github.com/gitleaks/gitleaks) (for pre-commit secret scanning): `brew install gitleaks`

One-shot:

```bash
./scripts/setup.sh
```

Or manually:

```bash
uv sync --all-groups
uv run playwright install chromium
cp .env.example .env  # fill in API keys
cp config/settings.dev.toml.example config/settings.dev.toml
uv run alembic upgrade head
uv run aeo --help
```

Wire pre-commit hooks (one-time, after clone):

```bash
uv run pre-commit install
```

## Usage

The `aeo` CLI exposes one subcommand per pipeline phase. Phases 1–4 are wired; later phases (`remediate`, `report`, …) exit with code 2 and a "implemented in phase N" hint.

### Environment

```bash
# At least one LLM key (simulate skips missing providers with a warn-log)
export ANTHROPIC_API_KEY=sk-ant-...
export OPENAI_API_KEY=sk-...        # optional
export GOOGLE_API_KEY=...            # optional
# PERPLEXITY_API_KEY is wired but not active yet (Open Decision #2)

# Use cheap dev models (claude-haiku, gpt-5-mini, gemini-flash) for iteration
export AEO_ENV=dev
```

Once-only DB setup if `data/aeo.db` doesn't exist: `uv run alembic upgrade head`.

### `aeo crawl` — Phase 1

```bash
uv run aeo crawl --url https://example-plumber.example/ --vertical plumbing --city Denver
```

Crawls the site, classifies the platform (WordPress/Wix/Squarespace/Webflow/Duda/React-SPA/raw HTML), snapshots every page to `data/snapshots/<run_id>/crawl/`, persists a `CrawlRow`.

### `aeo audit` — Phase 2

```bash
uv run aeo audit --url https://example-plumber.example/ --vertical plumbing --city Denver
```

Crawls + runs the 10 AEO checkers (100-point rubric: robots.txt, sitemap, JSON-LD, llms.txt, agents.md, agent-permissions, NAP consistency, semantic HTML, SSR, token budget). Prints a colored breakdown.

### `aeo simulate` — Phase 3

Fans a vertical-driven query bank out across configured LLM providers with web grounding, snapshots every response, persists per-call `SimulationRow` + run-level cost rollup.

**Dry-run first** (zero cost, zero HTTP — always do this before a paid run):

```bash
uv run aeo simulate --url https://example-plumber.example/ --vertical plumbing --city Denver --dry-run --yes
```

**Live, full DAG** (crawl → audit → simulate):

```bash
uv run aeo simulate --url https://example-plumber.example/ --vertical plumbing --city Denver --yes
```

**Live, cached** (skip crawl/audit; reuses a business from a prior `aeo crawl`/`aeo audit` run on the same domain):

```bash
# Prereq: a prior aeo crawl or aeo audit run for this domain
uv run aeo simulate --domain example-plumber.example --vertical plumbing --city Denver --yes
```

`--url` and `--domain` are mutually exclusive; exactly one is required.

Useful flags:

| Flag | Effect |
|---|---|
| `--models claude-opus-4-7,gpt-5` | Override the default model list (`config/settings.toml::simulate.default_models`) |
| `--neighborhood "Capitol Hill"` | Interpolated into query templates (`{neighborhood}`) |
| `--dry-run` | Print projected cost + queries, make zero API calls |
| `--yes` | Skip the budget-prompt confirmation |
| `--force` | Override budget caps (use with care; charges your keys) |
| `--max-depth N` / `--max-pages N` | Limit crawl scope on the `--url` path |
| `aeo simulate --help` | Full flag reference |

Cost discipline:

- Per-run + daily budget caps in `config/settings.toml::budgets` are enforced *before* any HTTP call. Aborts with `BudgetExceeded` unless `--force`.
- All four provider clients (Anthropic, OpenAI, Perplexity, Gemini) skip with a warn-log if their key is absent; `NoUsableLLMClientsError` only fires when *no* requested model has a key.
- `data/logs/spend.jsonl` is an append-only audit trail of every paid call.

### `aeo analyze` — Phase 4

LLM-as-judge over an existing run's simulations. Re-judges idempotently (delete-then-insert), so re-running is safe.

```bash
uv run aeo analyze --run-id <run_id_from_simulate>
```

Useful flags:

| Flag | Effect |
|---|---|
| `--run-id` | **Required.** The simulate run to analyze. |
| `--judge-sample-rate 0.5` | Fraction of `SimulationRow`s to send to the judge (default 1.0). Non-sampled rows get heuristic-only verdicts (no LLM cost). |

Prereqs: at least one `aeo simulate` run for the same `run_id`. Output lands as `AnalysisRow` + `CompetitorMentionRow` + `HallucinationRow` joined back to each `SimulationRow.id`. Headline numbers (appeared count, judged count, hallucinations, top competitors) print via `cli_render.render_analysis_results`.

### `aeo resume` — recover an interrupted run

```bash
uv run aeo resume --run-id <run_id>
```

LangGraph's SQLite checkpointer restarts from the last successful node. Useful if a long crawl was killed mid-pipeline.

## Local UI (Streamlit)

A single-process Streamlit app at `src/aeo/web/streamlit/` for browsing past runs and triggering new ones interactively. Single command starts both the backend and the browser client:

```bash
uv sync --extra ui        # one-time: install streamlit
make ui                    # opens http://localhost:8501 in your browser
make ui-seed               # optional: run a quick audit so the UI has data to show
make ui-clean              # destructive: wipe data/aeo.db + snapshots + logs + checkpoints
```

Four pages, accessible via the sidebar:

| Page | What it does |
|---|---|
| **All Runs** | Lists every persisted run with sim count, analyzed count, and a status badge that promotes to ✨ once a run has analyses. Click into a run to drill through Crawl / Audit / Simulate / Analyze / Errors sub-tabs. |
| **Run Pipeline** | Four trigger cards (crawl / audit / simulate / analyze) backed by `aeo.orchestrate.driver`. Long ops run in a daemon thread; live progress polled from the structured log. |
| **Resume** | Lists runs that started but never produced an `AuditRow` and still have a LangGraph checkpoint on disk. One-click resume. |
| **Models & Costs** | Read-only view of `config/models.yaml` plus a cost calculator (N queries × M models, defaults match `estimate_simple`). |

### API key entry

If `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `PERPLEXITY_API_KEY` / `GOOGLE_API_KEY` aren't set in your shell when you run `make ui`, a sidebar form lets you paste them in. Keys are written straight to `os.environ` in the running process and picked up by the next simulate call — no persistence to disk, no display of saved values anywhere in the UI, and Streamlit's "show password" toggle is suppressed via CSS. Restart Streamlit to clear.

## Secret scanning

[gitleaks](https://github.com/gitleaks/gitleaks) runs on every commit via pre-commit and scans staged changes against the default ruleset plus the project allowlists in [`.gitleaks.toml`](.gitleaks.toml). Manual scans:

```bash
make gitleaks         # full git-history scan
gitleaks dir          # working-tree scan
```

If a real false positive trips the hook (e.g. a new model ID), add a minimal allowlist block to `.gitleaks.toml` — never disable a rule globally. If gitleaks flags a real secret you committed, rotate it before doing anything else; rewriting history alone does not invalidate a leaked key.

## Phase status

The build progresses through phases tracked in `docs/PLAN.md`.

| Phase | Status | What it ships |
|---|---|---|
| 0 — Foundation | done | Deps, persistence, observability, Pydantic contracts, CLI shell |
| 1 — Crawl + orchestrator | done | 7-platform registry, render-mode pair, LangGraph DAG with checkpoint resume |
| 2 — Audit | done | 10 checkers, 100-point rubric, deterministic scoring |
| 3 — Simulate | done | 4 LLM clients (Claude / GPT / Perplexity / Gemini), concurrent runner, budget pre-flight, snapshot-then-DB atomicity, CLI |
| 4 — Analyze | done | LLM-as-judge over simulation responses, heuristic + judge fan-in, idempotent re-runs, hallucination + competitor detection |
| 5 — Competitive intel | future | Cross-run leaderboards |
| 6 — Remediate | future | Generate deploy-ready assets (llms.txt, robots.txt, schema, …) |
| 7 — Report | future | Sales-grade PDF reports |
| 8 — Batch + ops | future | CSV batching, replay, costs CLI |
| 9 — Vertical expansion | future | Bank suggest, additional vertical YAMLs |

Per-phase implementation notes and the Progress Log live in `docs/PLAN.md`.
