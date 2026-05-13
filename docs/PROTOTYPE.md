# AEO Platform — Prototype State

A snapshot of what the AEO prototype actually does today, what each phase is, every framework / tool in the stack, and how they connect. The full spec is in [`AEO-Platform-PRD.md`](../AEO-Platform-PRD.md); long-form plan in [`PLAN.md`](./PLAN.md); deeper architecture in [`ARCHITECTURE.md`](./ARCHITECTURE.md). This file is the fast tour.

---

## 0 · Glossary — what the words mean

**Entry.** The two ways a run starts: the `aeo` Typer CLI (`aeo audit`, `aeo scan`, `aeo resume …`) or the Streamlit UI at `http://localhost:8501`. Both call into the driver — neither holds business logic.

**Driver.** `orchestrate/driver.py`. The glue between an entry point and the LangGraph DAG. It builds the initial `WorkflowState`, seeds the `BusinessRow` if missing, opens the `AsyncSqliteSaver` checkpoint, compiles the graph with the right node set for the requested command, and `await graph.ainvoke(state)`. On resume it reads the last checkpoint instead of starting fresh.

**Crawl.** Phase 1. BFS-fetches the site with two captures per page (JS-rendered via Crawl4AI/Playwright + no-JS via httpx), pulls aux files (robots.txt, llms.txt, AGENTS.md, sitemap.xml, well-known/*), runs the Markdown-negotiation probe, classifies the publishing platform from `crawl_profiles.yaml`, extracts ground-truth `BusinessFacts` (phone, address, hours, services) from the rendered DOM, and detects anti-bot blocks rather than crashing. Output is a single `CrawlResult` Pydantic model that downstream phases consume.

**Audit — "is your website *technically* AI-readable?"** A static rubric scoring the crawled site against 15 checkers worth 119 points: robots.txt, llms.txt, AGENTS.md, SSR, semantic HTML, token budget, schema.org/JSON-LD, sitemap, NAP consistency, agent-permissions, plus the iAR-parity additions (Markdown negotiation, llms.txt content depth, Web Bot Auth, MCP server cards, Agent Skills index). Output is a percentage band (Critical → Poor → Adequate → Strong) plus a punch list of what's missing. The **cause hypothesis** — the things that *should* affect AI visibility.

**Simulate — "does it actually work?"** Runs 40+ vertical-specific buyer queries ("plumber near Austin", "emergency hot water repair Austin TX") against Claude, GPT, Perplexity, and Gemini *with web grounding enabled* and captures exactly what each model returned. VCR cassettes replay in tests; live calls are cost-gated. The **symptom measurement** — empirical proof of whether the business surfaces in AI answer engines today.

**Analyze — "what does that mean?"** Turns raw simulation transcripts into structured findings: was the business mentioned (rapidfuzz fuzzy matcher), in what context and sentiment (Claude Sonnet 4.6 as judge with externalized prompts), did the model hallucinate the phone/address/hours (deterministic check against the crawled `BusinessFacts`), which competitors got named instead, and what's the cross-model confidence. The **diagnosis** — without it you have 160 transcripts; with it you have "you appear in 8% of relevant queries, Perplexity invents your phone number, your top 3 competitors are X/Y/Z."

The arc together: audit says *why it should be broken*, simulate proves *it is broken*, analyze pinpoints *exactly what's broken and who's beating you*.

**Snapshot, not a chain.** Audit and simulate are independent measurements of the same instant — nothing in audit assumes any change has been deployed or that AI crawlers have re-indexed. When they correlate (low audit → low simulate), the cause hypothesis is supported. When they diverge (clean audit, still invisible in simulate), that's itself a finding — usually a brand-authority / backlink gap, or LLM training-data older than the site's recent improvements. In the future remediation loop (Phase 6+), audit lift is **deterministic and same-day** once the customer deploys generated assets; simulate lift is **probabilistic and rolls in over days-to-months** because of two independent lags — traditional search indices (Bing/Brave/Google) re-crawling to update grounded-mode SERPs, and LLM providers re-training or re-indexing their own crawls. The prospect report has to set that expectation explicitly rather than promise same-day visibility.

Phases 5–7 (not yet built) close the loop with a competitor leaderboard, asset generation, and the prospect PDF.

---

## 1 · Pipeline at a glance

The product is a 7-node LangGraph DAG. Each node is a pure Python module; each edge is a Pydantic contract; each artifact is snapshotted to disk before its DB row commits.

```mermaid
%%{init: {'theme':'dark','flowchart':{'curve':'basis'}}}%%
graph LR
    classDef shipped fill:#0a2a1a,stroke:#20c878,stroke-width:1.5px,color:#d6ffe8;
    classDef pending fill:#241407,stroke:#ff6b35,stroke-width:1.5px,color:#ffe4d1;
    classDef persist fill:#1a0f2e,stroke:#8c5cff,stroke-width:1.5px,color:#ece1ff;
    classDef edge fill:#0b1220,stroke:#20c8f0,stroke-width:1.5px,color:#e6f7ff;

    CLI([aeo CLI · Typer]):::shipped
    UI([Streamlit UI<br/>app.py + 5 views]):::shipped
    ORCH([LangGraph DAG<br/>+ SQLite checkpoint]):::shipped

    C[crawl<br/>Crawl4AI · Playwright · httpx<br/>platform registry · antibot]:::shipped
    A[audit · 15 checkers · 119 pts<br/>10 PRD §8.2 + 5 iAR-parity]:::shipped
    S[simulate · 4 LLMs<br/>Anthropic · OpenAI · Perplexity · Gemini]:::shipped
    AN[analyze<br/>rapidfuzz matcher · LLM-as-judge<br/>hallucination · confidence]:::shipped
    I[intel<br/>competitor leaderboard]:::pending
    R[remediate<br/>6 assets + DEPLOY.md]:::pending
    RP[report<br/>WeasyPrint PDF · 4 types]:::pending

    DB[(SQLite · WAL<br/>11 ORM tables)]:::persist
    FS[(data/snapshots/<br/>per-run blobs)]:::persist

    CLI --> ORCH
    UI --> ORCH
    ORCH --> C --> A --> S --> AN -.next.-> I -.next.-> R -.next.-> RP
    C & S & AN -.snapshot.-> FS
    C & A & S & AN -.row.-> DB
    DB -.checkpoint.-> ORCH
```

Green = shipped and exercised by tests + the Streamlit UI. Orange = scaffolded in `cli.py` (raises `typer.Exit(2)` until the phase ships); persistence tables already exist.

---

## 2 · Tech stack — every layer

```mermaid
%%{init: {'theme':'default'}}%%
flowchart TB
    classDef layer fill:#e8f4ff,stroke:#20c8f0,color:#02263a;
    classDef tool fill:#f4f0ff,stroke:#8c5cff,color:#2a1a4a;
    classDef ext fill:#fff7e6,stroke:#ff6b35,color:#3a1f04;

    subgraph "Entry points"
      direction LR
      L1[Typer CLI<br/>aeo …]:::layer
      L2[Streamlit UI<br/>localhost:8501]:::layer
    end

    subgraph "Orchestration"
      L3[LangGraph StateGraph<br/>AsyncSqliteSaver checkpoints]:::layer
    end

    subgraph "Domain modules"
      direction TB
      D1[crawl/]:::layer
      D2[audit/]:::layer
      D3[simulate/]:::layer
      D4[analyze/]:::layer
    end

    subgraph "Cross-cutting"
      X1[Pydantic v2 types<br/>at every boundary]:::layer
      X2[structlog JSON logs<br/>+ run_id binding]:::layer
      X3[observe/budget<br/>pre-flight cost gate]:::layer
      X4[utils/http · utils/retry<br/>tenacity wrappers]:::layer
    end

    subgraph "Persistence"
      P1[SQLAlchemy 2.0 ORM<br/>11 tables]:::layer
      P2[Alembic migrations]:::layer
      P3[SQLite + WAL]:::ext
      P4[data/snapshots/*.json.gz]:::ext
    end

    subgraph "External SDKs"
      direction LR
      E1[anthropic]:::ext
      E2[openai]:::ext
      E3[google-genai]:::ext
      E4[Perplexity<br/>via httpx]:::ext
      E5[Crawl4AI<br/>+ Playwright]:::ext
    end

    subgraph "Dev & test"
      T1[pytest + pytest-asyncio]:::tool
      T2[VCR.py cassettes]:::tool
      T3[ruff lint+format]:::tool
      T4[mypy strict]:::tool
      T5[gitleaks · pre-commit]:::tool
      T6[uv package manager]:::tool
    end

    L1 & L2 --> L3 --> D1 & D2 & D3 & D4
    D1 --> E5
    D3 --> E1 & E2 & E3 & E4
    D4 --> E1
    D1 & D2 & D3 & D4 --> X1 & X2 & X3 & X4
    D1 & D2 & D3 & D4 --> P1
    P1 --> P2 --> P3
    D1 & D3 & D4 --> P4
```

---

## 3 · Phase status

```mermaid
%%{init: {'theme':'default'}}%%
stateDiagram-v2
    [*] --> P0
    P0: Phase 0 — Foundation ✓
    P1: Phase 1 — Crawl + Orchestrator ✓
    P2: Phase 2 — Audit (15 checkers) ✓
    P2b: iAR-parity extension ✓
    P3: Phase 3 — LLM Simulation ✓
    P4: Phase 4 — Analysis ✓
    UI: Streamlit UI (Phases 1–4) ✓
    P5: Phase 5 — Competitive intel
    P6: Phase 6 — Remediation + Diff
    P7: Phase 7 — PDF Reports
    P8: Phase 8 — Batch + Replay + Ops
    P9: Phase 9 — Verticals + DoD

    P0 --> P1 --> P2 --> P2b
    P2b --> P3 --> P4 --> UI
    UI --> P5 --> P6 --> P7 --> P8 --> P9 --> [*]
```

---

## 4 · What each phase does (current state)

| Phase | Status | What's in the repo today |
|---|---|---|
| **0 · Foundation** | ✅ shipped | Typer CLI shell, Pydantic types for every boundary, 11 SQLAlchemy ORM tables, Alembic baseline + WAL-enabled SQLite, structlog JSON logging with run-id binding, pre-flight cost projection + budget guards, `tests/test_no_stubs.py` + `tests/test_invariants.py` enforcement. |
| **1 · Crawl + Orchestrator** | ✅ shipped | `crawl/ingest.py` BFS crawl with politeness limiter, `Crawl4AIFetcher` (rendered) + `HttpxFetcher` (no-JS) + `FileFetcher` (fixtures), `crawl/platforms.py` registry for Wix/Squarespace/Webflow/Duda/WordPress/raw_html/react_spa (raw_html is now the unconditional fallback), `crawl/ground_truth.py` for NAP/services/hours, `crawl/antibot.py` for Cloudflare/Akamai/PerimeterX, `orchestrate/workflow.py` LangGraph DAG + `AsyncSqliteSaver` checkpoint resume via `aeo resume --run-id X`. |
| **2 · Audit engine** | ✅ shipped (10 + 5) | All 10 PRD §8.2 checkers (`robots_txt`, `llms_txt`, `agents_md`, `ssr`, `semantic`, `token_budget`, `schema_org`, `sitemap`, `nap_consistency`, `agent_permissions`) plus 5 iAR-parity additions (`markdown_negotiation`, `content_signals`, `web_bot_auth`, `mcp_server_card`, `agent_skills_index`). 119 points total, percentage-based bands (>80 Strong → >60 Adequate → >30 Poor → else Critical). |
| **3 · LLM Simulation** | ✅ shipped | `ModelClient` ABC with 4 providers (`anthropic`, `openai`, `perplexity`, `gemini`), query bank loader (vertical-aware), concurrent runner, VCR-by-default cassettes, pre-flight cost estimator, `aeo simulate` CLI. |
| **4 · Analysis** | ✅ shipped | `rapidfuzz` business-name matcher, Claude Sonnet 4.6 LLM-as-judge with externalized prompts in `analyze/prompts/`, deterministic hallucination detector cross-checking LLM claims against `BusinessFacts`, cross-model confidence aggregation, idempotent persist by `(run_id, query_id, model)`. |
| **UI (cross-phase)** | ✅ shipped | Streamlit single-process app — `app.py` router + views for `demo`, `trigger`, `runs`, `models`, `resume`. Prospect-style 3-step demo (URL → audit → simulate → analyze), Run History browser, per-run drill-down (audit checks, simulations, analyses), cost surfaces. Background worker thread runs the LangGraph pipeline; SQLite WAL keeps CLI + UI from deadlocking. |
| **5 · Competitive intel** | ⏳ pending | Schema row (`CompetitorMentionRow`) exists; CLI commands `aeo intel leaderboard` / `aeo intel competitors` scaffolded. |
| **6 · Remediation + Diff** | ⏳ pending | `AssetRow` exists; six generators (llms.txt, robots.txt, AGENTS.md, schema.json, sitemap.xml, DEPLOY.md) + score/simulation diff math not yet built. |
| **7 · Reporting** | ⏳ pending | `weasyprint` + `jinja2` + `matplotlib` are in deps, no renderer yet. Four report types planned (Audit, Visibility, Remediation, Diff). |
| **8 · Batch + Replay + Ops** | ⏳ pending | `aeo batch`, `aeo replay`, `aeo costs --month`, `aeo show {business,run,simulations}`, `aeo bank list/validate`, `aeo prune` all stubbed in `cli.py`. |
| **9 · Verticals + DoD** | ⏳ pending | `config/verticals/` has 1 vertical (plumbing); HVAC + dentistry + legal pending; `aeo bank suggest` stubbed. |

---

## 5 · Frameworks & libraries

| Layer | Library | Why |
|---|---|---|
| **CLI** | `typer` | Argparse + nice help out of the box; entry point `aeo = "aeo.cli:app"`. |
| **UI** | `streamlit` (optional extra) | Single-process local UI for the prototype demo. Uses native `st.query_params` for shareable run links. |
| **Types** | `pydantic` v2 + `pydantic-settings` | Every cross-module boundary is a Pydantic model with `extra="forbid"` (invariant §15.7). |
| **Config** | `pydantic-settings` + TOML | `config/settings.toml` (prod) and `settings.dev.toml` (cheap caps); env-driven via `AEO_ENV`. |
| **Orchestration** | `langgraph` + `langgraph-checkpoint-sqlite` (async) | Each node is `(state) -> dict` async; checkpoints land in SQLite for resume. |
| **Crawl** | `crawl4ai` + `playwright` (rendered) · `httpx` (no-JS + aux files) · `lxml` + `beautifulsoup4` (parsing) | JS-rendered vs no-JS diff is core to the SSR checker; Playwright bundles its own Chromium. |
| **HTTP discipline** | `httpx` + `tenacity` via `utils/http.py` + `utils/retry.py` | Invariant §15.4 — no raw `httpx` outside `utils/http.py`; everything goes through `with_retries`. |
| **LLM SDKs** | `anthropic`, `openai`, `google-genai`, Perplexity (raw httpx) | All wrapped behind `simulate/models/base.ModelClient`. Judge in `analyze/` uses Anthropic directly. |
| **Persistence** | `sqlalchemy` 2.0 ORM + `alembic` + SQLite (WAL) + `aiosqlite` (pinned `<0.21` for LangGraph compat) | Atomic write order: blob → filesystem → DB row. 11 tables. WAL was added so the CLI + Streamlit don't deadlock. |
| **Snapshots** | gzip-JSON blobs under `data/snapshots/{run_id}/{stage}/…` | Full-fidelity per-stage artifacts; queryable summary lives in SQLite. |
| **Content/analysis** | `rapidfuzz` (fuzzy match), `tiktoken` (token budget checker), `pyld` (JSON-LD) | rapidfuzz is the matcher in `analyze/`; tiktoken powers the audit's token-budget rubric. |
| **Reporting** (Phase 7 deps present) | `jinja2`, `weasyprint`, `matplotlib` | Not yet used. |
| **Observability** | `structlog` (JSON), `observe/costs.py`, `observe/budget.py` | Run-id binding via `bind_run_id` context manager; budget invariant test. |
| **Test/CI** | `pytest`, `pytest-asyncio`, `pytest-cov`, `vcrpy`, `pytest-recording`, `ruff`, `mypy`, `gitleaks`, `pre-commit` | VCR cassettes by default; `make live-record LIVE=1` to refresh against real APIs. |
| **Tooling** | `uv` (package + venv), `hatchling` (build) | One-command bootstrap via `./scripts/setup.sh`. |

---

## 6 · How the pieces connect

A single end-to-end audit:

1. **Entry** — `aeo audit --url https://example.com --vertical plumbing` (or click "Run Step 1" in the Streamlit Demo view).
2. **Driver** — `orchestrate/driver.py` builds a `WorkflowState`, opens the AsyncSqliteSaver, compiles the LangGraph DAG with the right nodes, and `await graph.ainvoke(state)`.
3. **Crawl node** — `crawl_site` BFS-crawls (politeness-limited) → produces a `CrawlResult` containing pages, ground-truth `BusinessFacts`, robots/sitemap/llms.txt/AGENTS.md/well-known/* aux files, a Markdown negotiation probe, and a platform_id. Snapshot is written, then `CrawlRow` committed.
4. **Audit node** — `audit/runner.py` runs 15 pure `(CrawlResult) -> CheckResult` checkers from the registry, computes a composite score against `max_score(CHECKERS)` (currently 119), assigns a percentage band, persists `AuditRow` + 15 `CheckResultRow`s.
5. **Simulate node** (when `aeo scan` or Step 2 from UI) — runs the query bank across 4 model clients concurrently, persists one `SimulationRow` per (query, model). VCR replays in tests; live calls cost-gated.
6. **Analyze node** — matches business names with rapidfuzz, judges presence/sentiment with Claude Sonnet 4.6, runs deterministic hallucination detection against `BusinessFacts`, aggregates cross-model confidence, persists `AnalysisRow` + `HallucinationRow`s. Idempotent on `(run_id, query_id, model)`.
7. **Resume** — any failure leaves a LangGraph checkpoint; `aeo resume --run-id X` picks up after the last successful node. Atomic blob-before-row write order means crashes leave orphan blobs (reconcilable), never orphan rows.

---

## 7 · Where everything lives

```
src/aeo/
├── cli.py              Typer commands (parse args → call modules; no business logic)
├── cli_render.py       Rich-based result rendering (status colors etc.)
├── config.py           pydantic-settings (TOML + env)
├── paths.py            All filesystem paths (Path SSOT)
├── crawl/              Phase 1 — ingest, fetchers, platform registry, antibot, ground truth
├── audit/              Phase 2 — runner, scoring, 15 checkers under checkers/
├── simulate/           Phase 3 — 4 ModelClient impls under models/, query bank, runner
├── analyze/            Phase 4 — matcher, judge, hallucination, confidence, persist, prompts/
├── orchestrate/        LangGraph DAG (workflow.py), checkpoint helpers, driver
├── persist/            ORM models, db session, snapshot writer, alembic migrations/
├── observe/            structlog setup, cost tracking, budget guard
├── types/              Pydantic types per phase (business, crawl, audit, simulate, analyze, …)
├── utils/              http, retry, text — the only place raw httpx is allowed
└── web/streamlit/      app.py + views/{demo,trigger,runs,models,resume}.py + worker thread

config/
├── settings.toml       Prod-ish defaults
├── settings.dev.toml   Dev caps (cheap models, $1/run, $5/day)
├── models.yaml         Provider/model registry
├── crawl_profiles.yaml Platform fingerprint registry (signatures + selectors)
└── verticals/          One YAML per vertical (just plumbing for now)

docs/
├── PROTOTYPE.md            ← this file
├── ARCHITECTURE.md         engineer's tour — 6 deep Mermaid diagrams
├── PLAN.md                 long-form implementation plan + invariants
├── ROADMAP.md              phase status board
├── QA-RUNBOOK.md           ten-minute smoke test
├── IAR-PARITY-HYBRID-PLAN.md     why the audit grew to 15 checkers
├── PLATFORM-DETECTION-FALLBACK-PLAN.md   why detect_platform stopped raising
└── …phase-specific plans, reviews, diagrams

tests/                  87 test files — unit/ + integration/ + fixtures/sites/
data/                   Local SQLite (aeo.db, WAL), snapshots/, logs/, checkpoints/
```

---

## 8 · How to run it

```bash
# One-shot dev bootstrap (uv + venv + playwright browsers + pre-commit)
./scripts/setup.sh

# Run the full check gate locally
make check                              # ruff + mypy + tests + gitleaks

# Single end-to-end audit from the CLI
AEO_ENV=dev uv run aeo audit \
  --url https://example-plumber.com \
  --vertical plumbing --city Austin

# Launch the Streamlit prototype UI (auto-opens browser)
make ui                                 # → http://localhost:8501

# Refresh VCR cassettes against real APIs (costs money — gated)
make live-record LIVE=1
```

Entry points: `aeo` console script (Typer), `streamlit run src/aeo/web/streamlit/app.py` (UI). Everything is single-host, single-process, SQLite-backed — no external services required for the prototype.

---

## 9 · Engineering invariants worth knowing

From `CLAUDE.md` §15 — enforced by `tests/test_invariants.py` and `tests/test_no_stubs.py`:

- No business logic in `cli.py`; renderers in `cli_render.py`.
- No raw `httpx` outside `utils/http.py`; all external HTTP goes through `with_retries`.
- All LLM calls via `simulate/models/`; no direct SDK calls elsewhere.
- All persistence through SQLAlchemy ORM; no raw SQL except in migrations.
- All cross-module data is Pydantic v2, never `@dataclass`.
- All paths are `pathlib.Path`, never `str`.
- All datetimes UTC, ISO 8601, timezone-aware.
- No prompt strings in Python — externalize to `.md` files under `*/prompts/`.
- No `try: except Exception: pass`. No stub bodies (`pass`/`...`/`NotImplementedError`) in `src/aeo/`.

---

## 10 · Pointers

- **Spec:** [`AEO-Platform-PRD.md`](../AEO-Platform-PRD.md)
- **Deep architecture:** [`docs/ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Long-form plan:** [`docs/PLAN.md`](./PLAN.md)
- **Status board:** [`docs/ROADMAP.md`](./ROADMAP.md) *(slightly stale on Phase 1-4 status — this file is more current)*
- **Smoke test:** [`docs/QA-RUNBOOK.md`](./QA-RUNBOOK.md)
- **Invariants:** [`CLAUDE.md`](../CLAUDE.md)
