# Roadmap

Where the build is, what each phase ships, what gates progression. The long-form plan lives in [`PLAN.md`](./PLAN.md); this is the at-a-glance.

---

## Phase status

```mermaid
%%{init: {'theme':'default'}}%%
stateDiagram-v2
    [*] --> P0
    P0: Phase 0 · Foundation ✓
    P1: Phase 1 · Crawl + Orchestrator
    P2: Phase 2 · Audit engine
    P3: Phase 3 · LLM Simulation
    P4: Phase 4 · Analysis
    P5: Phase 5 · Competitive intel
    P6: Phase 6 · Remediation + Diff
    P7: Phase 7 · Reporting (PDF)
    P8: Phase 8 · Batch + Replay + Ops
    P9: Phase 9 · Verticals + DoD
    P0 --> P1
    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> P5
    P5 --> P6
    P6 --> P7
    P7 --> P8
    P8 --> P9
    P9 --> [*]
    note right of P0
      Shipped 2026-05-11
      11 ORM tables · all Pydantic types
      structlog · budget · Typer shell
      92 tests · 91% coverage
    end note
    note right of P1
      In progress
      Crawl4AI · Playwright · platform registry
      ground-truth extraction · checkpoint resume
      Strict TDD from here forward
    end note
```

---

## What each phase ships

```mermaid
%%{init: {'theme':'default'}}%%
gantt
    title AEO Platform — phased delivery
    dateFormat YYYY-MM-DD
    axisFormat %b %d
    todayMarker off

    section Foundation
    Phase 0 · skeleton + types + ORM        :done, p0, 2026-05-01, 2026-05-11

    section Engine
    Phase 1 · crawl + LangGraph + resume    :active, p1, 2026-05-12, 5d
    Phase 2 · 10 checkers · 100-pt audit    :p2, after p1, 5d
    Phase 3 · 4 LLM clients · query bank    :p3, after p2, 6d
    Phase 4 · matcher · judge · hallucinations :p4, after p3, 5d
    Phase 5 · competitor intel · leaderboard :p5, after p4, 3d

    section Deliverables
    Phase 6 · 6 remediation assets + diff   :p6, after p5, 5d
    Phase 7 · 4 PDF report types            :p7, after p6, 4d

    section Operations
    Phase 8 · batch · replay · ops · prune  :p8, after p7, 4d
    Phase 9 · 4 verticals · bank suggest · DoD :p9, after p8, 4d
```

Durations are estimates from `docs/PLAN.md` workscope, not commitments.

---

## Phase-by-phase shipping list

| Phase | Status | What ships | Headline gate |
|---|---|---|---|
| **0 · Foundation** | ✅ Complete (2026-05-11) | Project skeleton, deps, Pydantic types, 11 ORM tables, Alembic initial migration, structlog, budget/cost, Typer CLI shell | All non-CLI Phase-0 tests green; ruff + mypy clean; ≥80% coverage; round-trip Alembic upgrade/downgrade/upgrade |
| **1 · Crawl + Orchestrator** | 🔧 In progress | Crawl4AI ingest, platform registry (Wix/Squarespace/Webflow/Duda/WordPress/raw_html/react_spa), JS vs no-JS diff, ground-truth extraction (phone/hours/services/address), atomic snapshot writer, LangGraph DAG with SQLite checkpoint, `aeo crawl` + `aeo resume` | Live smoke per registered platform; unregistered-platform refusal with diagnostic; ≥80% coverage on `crawl/` and `orchestrate/` |
| **2 · Audit engine** | ⏳ Pending | 10 checkers (robots, llms.txt, agents.md, ssr, semantic, token_budget, schema.org, sitemap, nap_consistency, agent_permissions), 100-pt scoring, `aeo audit` | **100% coverage on `audit/checkers/`** (PRD §14); deterministic score on fixtures; audit node in DAG |
| **3 · LLM Simulation** | ⏳ Pending | `ModelClient` ABC + 4 providers (Anthropic/OpenAI/Perplexity/Gemini), query bank, concurrent runner, pre-flight cost estimator, dry-run, `aeo simulate` | VCR cassettes in CI; auth-fail-fast; budget invariant test; ≤20% estimator deviation |
| **4 · Analysis** | ⏳ Pending | rapidfuzz matcher, LLM-as-judge (Claude Sonnet 4.6) with externalized prompts, hallucination detector (LLM claim vs ground truth), confidence aggregation, `aeo analyze` | Planted-hallucination fixtures detected; judge prompt snapshot stable; ≥90% coverage on judge/matcher/hallucination |
| **5 · Competitive intel** | ⏳ Pending | Competitor aggregation, leaderboard ranking, `aeo intel leaderboard`, `aeo intel competitors` | Deterministic top-N on fixtures; 0 results when DB empty; ≥85% coverage on `intel/` |
| **6 · Remediation + Diff** | ⏳ Pending | 6 generators (llms.txt, robots.txt, AGENTS.md, schema.json, sitemap.xml, DEPLOY.md), versioning by content hash, score-diff + simulation-diff math, `aeo remediate` | All 6 assets pass parser-level validators; 100% coverage on generators and diff math; diff(self,self)==0 |
| **7 · Reporting** | ⏳ Pending | Jinja2 + WeasyPrint, 4 report types (Audit, Visibility, Remediation, Diff), vendored fonts, i18n stub | "Would I hand this to a real prospect on a tablet?" manual gate; deterministic HTML snapshots; PDF first-page hash stable |
| **8 · Batch + Replay + Ops** | ⏳ Pending | `aeo batch <csv>`, `aeo replay`, `aeo costs --month`, `aeo show {business,run,simulations}`, `aeo bank list/validate`, `aeo prune` | 5-site batch with per-business isolation; replay charges $0; orphan reconciliation; **DoD #2 + #5 satisfied** |
| **9 · Verticals + DoD** | ⏳ Pending | HVAC + dentistry + legal YAMLs, `aeo bank suggest`, benchmark.py, full README, **PRD §17 Definition of Done verified end-to-end** | All 7 DoD checklist items pass; fresh-clone bootstrap under 15 minutes |

---

## Cross-cutting practices (apply to every phase)

- **Strict TDD from Phase 1 forward.** Red-run captured before green. Phase 0 was implementation-first by acknowledged exception; the bar from here is non-negotiable.
- **VCR-by-default cost discipline.** CI runs with `record_mode='none'` — missing cassette = failed test.
- **Dev-mode budget caps.** `AEO_ENV=dev` → cheap models + $1 per-run + $5/day hard caps.
- **Stub guardrails.** `tests/test_no_stubs.py` bans `pass`/`...` bodies and `NotImplementedError` in `src/aeo/`.
- **One commit per phase.** Conventional commits, `feat(phase-N): ...`, co-authored trailer.
- **Plain local commits — no push, no PR** (per founder preference).

---

## Quick links

- **Long-form plan with subtasks and gates →** [`PLAN.md`](./PLAN.md)
- **Architecture overview →** [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Sales lens →** [`AGENCY-NARRATIVE.md`](./AGENCY-NARRATIVE.md)
- **Spec →** [`AEO-Platform-PRD.md`](../AEO-Platform-PRD.md)
- **Engineering invariants →** [`CLAUDE.md`](../CLAUDE.md)
