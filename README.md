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

## Secret scanning

[gitleaks](https://github.com/gitleaks/gitleaks) runs on every commit via pre-commit and scans staged changes against the default ruleset plus the project allowlists in [`.gitleaks.toml`](.gitleaks.toml). Manual scans:

```bash
make gitleaks         # full git-history scan
gitleaks dir          # working-tree scan
```

If a real false positive trips the hook (e.g. a new model ID), add a minimal allowlist block to `.gitleaks.toml` — never disable a rule globally. If gitleaks flags a real secret you committed, rotate it before doing anything else; rewriting history alone does not invalidate a leaked key.

## Phase status

The build progresses through phases tracked in `docs/PLAN.md`. Current phase: **Phase 0 — Foundation**.

Phase 0 ships the project skeleton: deps, persistence, observability, all Pydantic type contracts, and the CLI shell. No business logic yet — that arrives in Phase 1 (crawl + audit).
