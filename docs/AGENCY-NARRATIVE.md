# Agency narrative

> **ChatGPT names one business. If it's not yours, it's your competitor's.**
> We make local professionals visible to AI — systematically, measurably, and with zip-code exclusivity.

This doc is the same engine described in [`ARCHITECTURE.md`](./ARCHITECTURE.md), told as a sales motion. It's the lens an Ovation AI rep, a partner, or an investor needs to see what the CLI actually *does* in the world.

---

## The motion, end to end

```mermaid
%%{init: {'theme':'dark','flowchart':{'curve':'basis'}}}%%
graph TB
    classDef rep fill:#0d1f3c,stroke:#c01818,color:#f4efe3;
    classDef engine fill:#08090e,stroke:#20c8f0,color:#e6f7ff;
    classDef artifact fill:#241407,stroke:#ff6b35,color:#ffe4d1;
    classDef close fill:#1a0f2e,stroke:#8c5cff,color:#ece1ff;

    A[Rep prospects a vertical x city<br/>plumbers · dentists · HVAC · legal]:::rep
    B[Door-knock<br/>walks in with the PDF]:::rep

    subgraph "What aeo did, the night before"
      direction TB
      C[aeo scan --url their-site.com<br/>--vertical plumbing --city Denver]:::engine
      D[7-node DAG runs in ~minutes]:::engine
      E[Audit · 32 of 100<br/>llms.txt missing · robots blocks GPTBot<br/>schema empty · NAP inconsistent]:::artifact
      F[Simulation · 40 queries x 4 LLMs<br/>business surfaces in 3 of 160<br/>3 competitors dominate]:::artifact
      G[Hallucinations · ChatGPT says<br/>your phone is 555-0000<br/>your hours are wrong]:::artifact
      H[Remediation bundle<br/>llms.txt · robots.txt · AGENTS.md<br/>schema.json · sitemap.xml · DEPLOY.md]:::artifact
      I[Diff PDF · before / after]:::artifact
    end

    J[Door-close offer<br/>$497 flat · 48h fix]:::close
    K[Delivery · webmaster drops bundle<br/>aeo scan re-run · diff PDF]:::close
    L[MPA close · $560–$2,625/mo retainer<br/>+ 1.5x for zip-code exclusivity]:::close

    A --> B
    B --> C --> D
    D --> E & F & G & H & I
    E & F & G --> J
    J --> H --> K --> I --> L
```

---

## Why this lands

Three things make the pitch close at the door:

1. **The audit score is undeniable.** The rep doesn't argue about whether the business is invisible — they hand over a number, with line-item findings the webmaster can verify in 30 seconds.
2. **The simulation is the receipt.** Four LLMs, forty queries, three appearances. The competitor that *did* appear is named. The buyer doesn't need to trust AI search is the future — they're looking at the present.
3. **The bundle ships same-day.** Other agencies sell strategy decks. We hand over `llms.txt`, `robots.txt`, `AGENTS.md`, `schema.json`, `sitemap.xml`, and a webmaster-grade `DEPLOY.md` — files that go straight into a webroot. The flat fee buys a fix, not a plan.

---

## Where the moat lives

Two assets compound with every run:

| Moat | What it is | Why it's defensible |
|---|---|---|
| **Query bank** | Per-vertical, per-geography templates of the queries customers actually use. Bootstrapped from PRD §8.3 (plumbing); extended via `aeo bank suggest` (Phase 9) from observed branded-query corpora. | Nobody else has run thousands of branded-query simulations across verticals. The bank is the result, and it improves every month. |
| **Longitudinal simulation history** | The `simulations` table's `ix_longitudinal(business_id, query_hash, model_id, run_at)` index. | One SQL query answers *"how has business X's surfacing on GPT-5 for query Q shifted over six months?"* — for every business we've ever scanned. |

The remediation playbooks (which content patterns actually lift visibility, learned from before/after diffs) compound on top of both.

---

## Economics — the unit math

The numbers below come from the Ovation business deck and growth projections — load-bearing for any "should we build this" conversation.

- **Entry offer:** **$497 flat**, 48-hour turnaround. Rep commission: 50% on door-close.
- **Self-service conversion:** 10–15% of entry-offer customers upgrade after seeing the delivery report.
- **Retainer tiers:** **$560–$2,625/mo**, dynamic by market size + competitor density.
- **Exclusivity add-on:** **1.5× retainer price** — locks competitors out of the same vertical × ZIP code contractually.
- **MPA close rate:** standard market price, 25% rep commission × 6 months.
- **Fixed platform cost:** ~$430–460/mo (Claude API + n8n + LLM Pulse + Airtable + tooling), covers 10–20 clients unlimited.
- **Dev-mode budget cap:** $1 per `aeo scan` run while iterating; $5/day hard cap. Production budgets in `config/settings.toml`.

The platform's cost discipline (VCR cassettes, pre-flight estimator, hard caps, cheap dev models) means dev-time spend is *visible* and *bounded* — not a recurring surprise on the AWS bill.

---

## What the rep actually carries

A tablet with **four PDFs** per prospect (PRD §11 report types):

- **Audit Report** — score + 10-checker findings, no simulations. Cheapest, fastest.
- **Visibility Report** — audit + 40-query simulation results. The "you're invisible" proof.
- **Remediation Report** — what changed, why, and the bundle summary. The delivery doc.
- **Diff Report** — before/after across audit score *and* simulation lift. The closer.

All four are rendered by the same WeasyPrint pipeline ([`src/aeo/report/`](../src/aeo/) — Phase 7) with vendored fonts so layout never breaks. The manual gate for Phase 7 is literally *"would Julian hand this to a real prospect on a tablet?"*

---

## Where this sits in the build

The agency motion needs the whole DAG, but specific moments unlock at specific phases:

| Sales moment | Unlocks at |
|---|---|
| "Here's your audit score" | Phase 2 |
| "Here's how often you surface" | Phase 3 |
| "Here's what ChatGPT got wrong about you" | Phase 4 |
| "Here are the competitors who *do* appear" | Phase 5 |
| "Here's the bundle — drop these in your webroot" | Phase 6 |
| "Here's the before/after PDF" | Phase 7 |
| "Here's the 50-plumber city sweep" | Phase 8 |

See [`ROADMAP.md`](./ROADMAP.md) for phase status.

---

## Quick links

- **Engineer's view of the same system →** [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Phase status →** [`ROADMAP.md`](./ROADMAP.md)
- **The spec →** [`AEO-Platform-PRD.md`](../AEO-Platform-PRD.md)
- **Business decks (HTML) →** `ovation-business-model.html` · `ovation-growth-projection.html` · `ovation-salessheet.html` · `ovation-website.html` (repo root)
