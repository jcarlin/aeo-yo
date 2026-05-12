# Architecture

One scroll. Six diagrams. Everything the next engineer (or LLM session) needs to form a mental model of the AEO Platform before reading the [PRD](../AEO-Platform-PRD.md) or [PLAN](./PLAN.md).

> **What this system is.** A Python CLI that audits an SMB website for AI-search readiness, runs that business's identity through Claude/GPT/Perplexity/Gemini with web grounding, judges whether they surface, generates a deploy-ready remediation bundle, and renders a before/after PDF — all behind one LangGraph DAG with checkpoint resume.

---

## 1 · The pipeline

The whole product is a 7-node LangGraph DAG. Every node is a pure module; every edge is a Pydantic contract; every artifact is snapshotted to disk before its DB row commits.

```mermaid
%%{init: {'theme':'dark','flowchart':{'curve':'basis'}}}%%
graph LR
    classDef phase fill:#0b1220,stroke:#20c8f0,stroke-width:1.5px,color:#e6f7ff;
    classDef done fill:#0a2a1a,stroke:#20c878,stroke-width:1.5px,color:#d6ffe8;
    classDef next fill:#241407,stroke:#ff6b35,stroke-width:1.5px,color:#ffe4d1;
    classDef persist fill:#1a0f2e,stroke:#8c5cff,stroke-width:1.5px,color:#ece1ff;

    CLI([aeo CLI<br/>Typer]):::done
    ORCH([Orchestrator<br/>LangGraph + SQLite checkpoint]):::done

    subgraph Ingest
      C[crawl<br/>Crawl4AI + Playwright<br/>JS vs no-JS diff]:::next
    end
    subgraph Score
      A[audit<br/>10 checkers · 100 pts]:::phase
    end
    subgraph Measure
      S[simulate<br/>4 LLMs · 40+ queries · grounded]:::phase
      AN[analyze<br/>matcher + LLM-as-judge<br/>+ hallucinations]:::phase
      I[intel<br/>competitor leaderboard]:::phase
    end
    subgraph Deliver
      R[remediate<br/>6 assets + DEPLOY.md]:::phase
      RP[report<br/>WeasyPrint PDF · 4 types]:::phase
    end

    DB[(SQLite<br/>11 tables)]:::persist
    FS[(snapshots/<br/>per-run blobs)]:::persist

    CLI --> ORCH
    ORCH --> C --> A --> S --> AN --> I --> R --> RP
    C -.snapshot.-> FS
    S -.snapshot.-> FS
    AN -.snapshot.-> FS
    C & A & S & AN & I & R & RP -.row.-> DB
    DB -.checkpoint.-> ORCH
```

**Why a DAG, not a script.** Each node checkpoints to SQLite via LangGraph. `aeo resume --run-id X` picks up at the last successful node. A simulate failure at query 37 of 80 doesn't lose the audit; an analyze failure doesn't re-pay for simulations. The same DAG drives `aeo scan` (full pipeline) and the per-stage commands (`aeo audit`, `aeo simulate`, `aeo report`, etc.).

**Atomic write order, every node:** blob → filesystem → DB row. Crashes leave orphan blobs (reconcilable via `aeo show simulations --orphans`), never orphan DB rows.

---

## 2 · Module map (what exists vs. what's coming)

Solid = Phase 0 (shipped). Outlined = phase that will fill it. The PRD's "no stubs" rule means no module exists until its phase ships — except `cli.py` subcommands, which raise `typer.Exit(2)` with their phase tag (CLI scaffolding ≠ module stubs).

```mermaid
%%{init: {'theme':'default'}}%%
graph TB
    classDef done fill:#d6ffe8,stroke:#20c878,stroke-width:2px,color:#0a2a1a;
    classDef p1 fill:#fff7e6,stroke:#ff6b35,stroke-width:1px,stroke-dasharray: 4 3,color:#241407;
    classDef p2 fill:#fff7e6,stroke:#ff6b35,stroke-width:1px,stroke-dasharray: 4 3,color:#241407;
    classDef p3 fill:#fff7e6,stroke:#ff6b35,stroke-width:1px,stroke-dasharray: 4 3,color:#241407;
    classDef later fill:#f4f0ff,stroke:#8c5cff,stroke-width:1px,stroke-dasharray: 4 3,color:#2a1a4a;

    subgraph "src/aeo/ — Phase 0 foundation"
      direction TB
      CLI[cli.py · Typer shell]:::done
      CFG[config.py · pydantic-settings]:::done
      PATHS[paths.py · Path SSOT]:::done

      subgraph types/
        T1[business · crawl · audit<br/>simulate · analyze · remediate<br/>diff · workflow]:::done
      end
      subgraph persist/
        P1[db.py · models.py · snapshots.py<br/>migrations/001_initial]:::done
      end
      subgraph observe/
        O1[logging · costs · budget]:::done
      end
      subgraph utils/
        U1[http · retry · text]:::done
      end
    end

    subgraph "Phase 1+ — fills in"
      direction TB
      CRAWL["crawl/ · ingest · politeness<br/>platforms · ground_truth · antibot"]:::p1
      ORCH["orchestrate/ · workflow · checkpoints"]:::p1
      AUDIT["audit/ · 10 checkers + scoring"]:::p2
      SIM["simulate/ · 4 model clients<br/>query_bank · runner · grounding"]:::p3
      ANALYZE["analyze/ · matcher · judge<br/>hallucination · confidence"]:::later
      INTEL["intel/ · competitors · leaderboard"]:::later
      REM["remediate/ · 6 generators<br/>+ versioning"]:::later
      DIFF["diff/ · score_diff · simulation_diff"]:::later
      REPORT["report/ · render · sections · assets"]:::later
    end

    CLI --> CRAWL & AUDIT & SIM & ANALYZE & INTEL & REM & REPORT
```

Already-present Phase-1 partials in `src/aeo/crawl/`: `snapshot.py`, `platforms.py`, `ground_truth.py` (test-first work in progress).

---

## 3 · Data flow & persistence

Pydantic types cross every module boundary (PRD §15 invariant 7). Each node's output becomes the next node's input and is also persisted in two places: a blob on disk (full fidelity) and a row in SQLite (queryable). The pair is atomic — blob first, then row.

```mermaid
%%{init: {'theme':'default'}}%%
flowchart TB
    classDef type fill:#e8f4ff,stroke:#20c8f0,color:#02263a;
    classDef table fill:#f4f0ff,stroke:#8c5cff,color:#2a1a4a;
    classDef blob fill:#fff7e6,stroke:#ff6b35,color:#3a1f04;

    subgraph "Pydantic contracts (in-memory, cross-module)"
      direction LR
      TY1[BusinessProfile]:::type
      TY2[CrawlResult]:::type
      TY3[AuditResult<br/>+ CheckResult + Finding]:::type
      TY4[ModelResponse<br/>+ Citation]:::type
      TY5[QueryAnalysis<br/>+ MatchResult]:::type
      TY6[RemediationBundle<br/>+ Asset]:::type
      TY7[ScoreDiff · SimulationDiff]:::type
    end

    subgraph "SQLite — 11 ORM tables"
      direction LR
      DB1[businesses]:::table
      DB2[runs]:::table
      DB3[crawls]:::table
      DB4[audits]:::table
      DB5[check_results]:::table
      DB6[simulations<br/><i>ix_longitudinal</i>]:::table
      DB7[analyses]:::table
      DB8[competitor_mentions]:::table
      DB9[hallucinations]:::table
      DB10[assets]:::table
      DB11[reports]:::table
    end

    subgraph "data/snapshots/&#123;run_id&#125;/ — disk blobs"
      direction LR
      BL1[crawl/ HTML + MD<br/>headers · timing]:::blob
      BL2[simulations/&#123;model&#125;/<br/>&#123;query_hash&#125;.json]:::blob
      BL3[analyses/<br/>judge outputs]:::blob
    end

    TY1 --> DB1
    TY2 --> BL1 --> DB3
    TY3 --> DB4 --> DB5
    TY4 --> BL2 --> DB6
    TY5 --> BL3 --> DB7 & DB8 & DB9
    TY6 --> DB10
    TY7 --> DB11
```

**The longitudinal index** `ix_simulations_longitudinal(business_id, query_hash, model_id, run_at)` is moat #2 — it answers *"how has this business's surfacing for `best plumber denver` on GPT-5 shifted month over month?"* with one query.

---

## 4 · Audit scoring — 100 points across 10 checkers

The headline number on the doorstep. Score bands: **0–30 Critical · 31–60 Poor · 61–80 Adequate · 81–100 Strong**.

```mermaid
%%{init: {'theme':'default'}}%%
pie showData
    title AEO Audit · 100-point rubric
    "llms.txt · 15" : 15
    "ssr · 15" : 15
    "schema.org · 15" : 15
    "robots.txt · 10" : 10
    "semantic · 10" : 10
    "token_budget · 10" : 10
    "nap_consistency · 10" : 10
    "agents_md · 5" : 5
    "sitemap · 5" : 5
    "agent_permissions · 5" : 5
```

| Checker | Pts | What it inspects |
|---|---|---|
| `llms_txt` | 15 | llms.txt at root, spec-compliant, token counts, priority sections |
| `ssr` | 15 | Critical content visible without JS; JS/no-JS diff below threshold |
| `schema_org` | 15 | LocalBusiness (or vertical subtype) JSON-LD; required props populated |
| `robots_txt` | 10 | Exists; doesn't block GPTBot/ClaudeBot/PerplexityBot/Google-Extended/OAI-SearchBot; sitemap referenced |
| `semantic` | 10 | Single H1, no level skips, semantic HTML5, clean markdown extraction |
| `token_budget` | 10 | Key pages < 8K tokens (tiktoken); flag bloated pages |
| `nap_consistency` | 10 | Name/Address/Phone consistent across home, contact, footer, schema (rapidfuzz) |
| `agents_md` | 5 | `AGENTS.md` or `CLAUDE.md` present at root |
| `sitemap` | 5 | `sitemap.xml` valid; referenced from robots.txt |
| `agent_permissions` | 5 | `agent-permissions.json` (fail-soft: absence → warn, not fail) |

100% test coverage on `audit/checkers/` is a Phase 2 gate (PRD §14).

---

## 5 · LLM normalization layer

Four providers, three SDKs, one REST client, four different web-grounding shapes — funneled into a single `ModelResponse` with normalized `Citation` objects. Swapping in vLLM later is one new `ModelClient` subclass.

```mermaid
%%{init: {'theme':'dark'}}%%
graph LR
    classDef prov fill:#0b1220,stroke:#20c8f0,color:#e6f7ff;
    classDef norm fill:#0a2a1a,stroke:#20c878,color:#d6ffe8;
    classDef unified fill:#241407,stroke:#ff6b35,color:#ffe4d1;

    A[Anthropic SDK<br/>web_search_20250305]:::prov
    O[OpenAI SDK<br/>web_search_preview]:::prov
    P[Perplexity REST<br/>sonar / sonar-pro<br/>native grounding]:::prov
    G[google-genai SDK<br/>google_search tool]:::prov

    AC[anthropic.py]:::norm
    OC[openai.py]:::norm
    PC[perplexity.py]:::norm
    GC[gemini.py]:::norm

    BASE{{simulate/models/base.py<br/>ModelClient ABC}}:::unified
    MR[(ModelResponse<br/>+ Citation list<br/>+ cost_usd<br/>+ latency_ms)]:::unified

    A --> AC --> BASE
    O --> OC --> BASE
    P --> PC --> BASE
    G --> GC --> BASE
    BASE --> MR

    R[runner.py<br/>tenacity retries<br/>auth-fail-fast<br/>pre-flight cost cap] --> BASE
```

**Cost discipline,** baked into the wrapper: pre-flight cost projection on every command, hard caps from `config/settings.toml`, `--dry-run` prints projected spend with zero API calls, VCR cassettes replay in CI at zero cost, dev mode (`AEO_ENV=dev`) swaps to cheap models with $1 per-run caps.

---

## 6 · Engineering invariants — the non-negotiable ten

The rules that keep the codebase production-grade from day one. Every diff is reviewed against this ring. (See [`CLAUDE.md`](../CLAUDE.md) §5 and [PRD §15](../AEO-Platform-PRD.md).)

```mermaid
%%{init: {'theme':'default'}}%%
mindmap
  root((10<br/>invariants))
    Boundaries
      1 · No business logic in cli.py
      5 · All LLM calls via simulate/models/
      6 · All persistence via SQLAlchemy ORM
    Contracts
      7 · All cross-module data is Pydantic
      8 · All prompts externalized to .md
    Hygiene
      2 · No bare except: pass
      3 · No mutable defaults · no import *
      4 · All HTTP via utils/retry.py
    Time & Path
      9 · All paths are pathlib.Path
      10 · All datetimes UTC · ISO 8601 · tz-aware
```

Enforced by:
- `tests/test_no_stubs.py` — bans `pass`/`...`-only bodies and `NotImplementedError` in `src/aeo/`.
- `ruff` + `mypy --strict` — both pass cleanly as a pre-commit hook.
- Coverage thresholds — ≥80% overall, **100% on `audit/checkers/`**, 100% on remediation generators and diff math.

---

## Quick links

- **Sales/agency lens of the same system →** [`AGENCY-NARRATIVE.md`](./AGENCY-NARRATIVE.md)
- **Phase status & what each phase ships →** [`ROADMAP.md`](./ROADMAP.md)
- **The full implementation plan →** [`PLAN.md`](./PLAN.md)
- **The spec →** [`AEO-Platform-PRD.md`](../AEO-Platform-PRD.md)
- **Engineering rules →** [`CLAUDE.md`](../CLAUDE.md)
- **Diagram sources (`.mmd`) →** [`diagrams/`](./diagrams/)
