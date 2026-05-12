# AEO Platform — Product Requirements Document

**Audience:** Claude Code (autonomous engineering agent)
**Author:** Founder, via Claude consultation
**Status:** Build-ready specification
**Build philosophy:** Right from the start. No v1/v2 stubs. Every module production-grade. CLI entrypoint only — API layer comes later by exposing existing modules through a thin web framework, so module boundaries must already support that.

---

## 1. Executive Summary

Build a Python-based platform that audits small business websites for Agentic Engine Optimization (AEO) readiness, simulates real LLM queries to measure whether the business surfaces in AI search responses, generates remediation assets (llms.txt, robots.txt, AGENTS.md, schema.org markup), and produces sales-grade before/after reports.

The platform is the production engine behind an agency that approaches SMBs (plumbers, dentists, HVAC, legal, etc.) with pre-built audits and remediations: *"You're invisible to ChatGPT. We already fixed it. Here's the proof. Flat fee."*

The output of this build is a CLI tool that runs locally, processes batches of SMB sites, and produces client-deliverable PDF reports plus asset bundles ready for deployment.

---

## 2. Business Context & Strategic Wedge

### The market shift
LLM-driven search (ChatGPT, Claude, Perplexity, Gemini grounding) is rapidly displacing traditional Google search for discovery queries. SMBs are silently absent from these responses because their sites are misconfigured for agent consumption: robots.txt blocks AI crawlers, no llms.txt, JS-rendered content invisible to single-fetch agents, no structured data, bloated pages truncated by context limits.

Most SMBs don't know this is happening. They see Google rankings holding but don't realize they're missing from a rapidly growing percentage of customer discovery queries.

### The wedge
Agency pre-scans SMBs in a city/vertical, generates remediation assets, walks in with proof of invisibility and a flat-fee offer to fix it. Converts to AEO consulting retainers with continuous monitoring and ongoing optimization.

### Why this platform must exist
- Existing tools (`agentic-seo`, Crawl4AI, LibreCrawl) handle pieces but not the end-to-end agency workflow.
- The defensible IP is the **query bank** (which queries actually surface local SMBs) and the **simulation history** (which content patterns shift rankings across models).
- Sales reps need polished deliverables on a tablet. Engineers need to iterate on query banks and analysis prompts. Both consume the same core engine.

### Where the moat lives
1. **Query bank quality** — accumulated knowledge of what queries customers actually use, by vertical and geography.
2. **Simulation history** — a longitudinal dataset of what surfaces in LLM responses for thousands of businesses across cities, models, and time. Nobody else will have this.
3. **Remediation playbooks** — which content patterns actually move rankings, learned empirically from before/after diffs.
4. **Hallucination detection** — surfacing where LLMs say wrong things about clients, which becomes a content-strategy upsell.

---

## 3. Product Vision & Principles

### Vision
A locally-runnable platform that turns "is this SMB visible to AI?" from an unknowable question into a measurable, fixable, billable workflow.

### Engineering principles

1. **No stubs, no placeholders.** Every module is production-grade from day one. If a feature is in the PRD, it works end-to-end.
2. **Modules over endpoints.** All business logic lives in pure-function modules. CLI is one entrypoint; future API is another. Modules never import from CLI.
3. **Explicit over implicit.** Configuration in YAML/TOML files, not magic env defaults. All thresholds, prompts, query banks, and budgets are inspectable and version-controlled.
4. **Reproducibility.** Every crawl, every LLM call, every analysis is snapshotted to disk. Re-running a scan with the same inputs produces the same outputs.
5. **Cost-aware.** Every LLM call logs tokens and dollar cost. Batch operations require explicit budget approval. Dry-run mode projects spend before committing.
6. **Idempotent.** Re-running any pipeline stage is safe. Database writes are versioned, not destructive.
7. **Observable.** Structured JSON logs, run IDs, latency tracking, full audit trail. If a simulation produces a surprising result six months later, we can trace exactly why.
8. **Internationalization-ready.** Strings, prompts, and query templates are externalized for future Spanish/LATAM expansion.
9. **Schema-driven.** Vertical taxonomies, query bank shapes, and report templates are data files. Adding HVAC or dentistry is configuration, not code.

---

## 4. Goals & Non-Goals

### In scope (this build)

- CLI-driven scan of one or many SMB websites
- Full AEO audit (robots.txt, llms.txt, AGENTS.md, SSR, semantic structure, token budget, schema.org, NAP consistency)
- Live agent simulation across ≥4 LLMs with web grounding enabled
- LLM-as-judge analysis with structured output and confidence scoring
- Remediation asset generation (llms.txt, robots.txt, AGENTS.md, schema.org JSON-LD, sitemap.xml)
- Deploy-instructions generator (per-client documentation telling their webmaster what to put where)
- Before/after diff engine with PDF report generation
- SQLite persistence with full snapshot history
- LangGraph orchestration with checkpoint resume
- Competitive intelligence accumulation across runs
- Hallucination detection (LLM-stated facts vs. ground truth)
- Cost tracking and hard budget caps
- Local execution only; no web server, no auth, no networking exposure

### Out of scope (future, but architecturally supported)

- Web API (modules must be API-ready; the API itself is later)
- Hosted multi-tenant SaaS
- Real-time dashboards
- Self-serve client portals
- MCP server wrapper
- White-label agency platform
- Self-hosted LLM-as-judge via vLLM (architecturally supported via swappable model interface)

---

## 5. Architecture Overview

```
                  ┌─────────────────────────────────┐
                  │           CLI (cli.py)          │
                  │  scan | simulate | remediate    │
                  │  report | batch | replay        │
                  └────────────┬────────────────────┘
                               │
                  ┌────────────▼────────────────────┐
                  │   Orchestrator (LangGraph)      │
                  │   workflow.py — DAG + state     │
                  └────────────┬────────────────────┘
                               │
        ┌──────────┬───────────┼───────────┬──────────┐
        ▼          ▼           ▼           ▼          ▼
    ┌───────┐  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐
    │ Crawl │  │ Audit  │  │Simulate│  │Remediat│  │ Report │
    │       │  │        │  │        │  │   e    │  │        │
    └───┬───┘  └───┬────┘  └───┬────┘  └───┬────┘  └───┬────┘
        │          │           │           │           │
        └──────────┴───────────┼───────────┴───────────┘
                               ▼
                      ┌────────────────┐
                      │  Persistence   │
                      │   (SQLite)     │
                      │  + Snapshots   │
                      │   (filesystem) │
                      └────────────────┘
```

State flows through the LangGraph workflow. Each node is a pure module. Checkpoint after each node so a failure mid-pipeline doesn't lose upstream work. Resume from last successful checkpoint.

---

## 6. Project Structure

```
aeo/
├── pyproject.toml
├── README.md
├── CLAUDE.md                    # Engineering notes & invariants for AI assistants
├── .env.example
├── config/
│   ├── settings.toml            # Global config (paths, budgets, defaults)
│   ├── verticals/
│   │   ├── plumbing.yaml        # Plumbing query templates + NAP patterns
│   │   ├── hvac.yaml
│   │   ├── dentistry.yaml
│   │   └── ...
│   ├── models.yaml              # LLM configuration (Claude, GPT, Perplexity, Gemini)
│   └── report_templates/
│       └── default.html.jinja
├── src/aeo/
│   ├── __init__.py
│   ├── cli.py                   # Typer CLI — entrypoint only
│   ├── config.py                # Config loading and validation (Pydantic models)
│   ├── crawl/
│   │   ├── __init__.py
│   │   ├── ingest.py            # Crawl4AI wrapper with snapshot writing
│   │   ├── snapshot.py          # Disk-based crawl snapshot persistence
│   │   └── politeness.py        # Rate limiting, User-Agent identification
│   ├── audit/
│   │   ├── __init__.py
│   │   ├── runner.py            # Orchestrates all checkers, scores result
│   │   ├── checkers/
│   │   │   ├── robots_txt.py
│   │   │   ├── llms_txt.py
│   │   │   ├── agents_md.py
│   │   │   ├── ssr.py
│   │   │   ├── semantic.py
│   │   │   ├── token_budget.py
│   │   │   ├── schema_org.py
│   │   │   ├── sitemap.py
│   │   │   ├── nap_consistency.py
│   │   │   └── agent_permissions.py
│   │   └── scoring.py           # 100-point composite score
│   ├── simulate/
│   │   ├── __init__.py
│   │   ├── query_bank.py        # Build query bank from vertical/location
│   │   ├── runner.py            # Concurrent multi-model query execution
│   │   ├── models/
│   │   │   ├── base.py          # ModelClient ABC — swappable for vLLM later
│   │   │   ├── anthropic.py
│   │   │   ├── openai.py
│   │   │   ├── perplexity.py
│   │   │   └── gemini.py
│   │   └── grounding.py         # Web search enablement per model
│   ├── analyze/
│   │   ├── __init__.py
│   │   ├── judge.py             # LLM-as-judge with structured output
│   │   ├── matcher.py           # Fuzzy name/URL/phone matching
│   │   ├── confidence.py        # Cross-model agreement scoring
│   │   ├── hallucination.py     # Detect false claims about business
│   │   └── prompts/             # Externalized analysis prompts
│   │       ├── judge.md
│   │       └── hallucination.md
│   ├── remediate/
│   │   ├── __init__.py
│   │   ├── llms_txt.py          # Generate proper llms.txt
│   │   ├── robots_txt.py        # Generate AI-crawler-friendly robots.txt
│   │   ├── agents_md.py
│   │   ├── schema_org.py        # LocalBusiness JSON-LD generator
│   │   ├── sitemap.py
│   │   ├── deploy_instructions.py  # Per-client deployment guide
│   │   └── versioning.py        # Asset versioning for rollback/A-B
│   ├── diff/
│   │   ├── __init__.py
│   │   ├── score_diff.py        # Audit score before/after
│   │   ├── simulation_diff.py   # Visibility change across queries/models
│   │   └── visual.py            # Diff visualizations for reports
│   ├── report/
│   │   ├── __init__.py
│   │   ├── render.py            # Jinja2 + WeasyPrint → PDF
│   │   ├── assets/
│   │   │   ├── styles.css
│   │   │   └── fonts/
│   │   └── sections/            # Modular report sections
│   ├── intel/
│   │   ├── __init__.py
│   │   ├── competitors.py       # Accumulate competitor data per city/vertical
│   │   └── leaderboard.py       # Top-surfacing businesses per market
│   ├── persist/
│   │   ├── __init__.py
│   │   ├── db.py                # SQLAlchemy engine + session
│   │   ├── models.py            # ORM models
│   │   ├── migrations/          # Alembic migrations
│   │   └── snapshots.py         # Filesystem snapshot management
│   ├── orchestrate/
│   │   ├── __init__.py
│   │   ├── workflow.py          # LangGraph DAG
│   │   ├── state.py             # Pydantic state schema
│   │   └── checkpoints.py
│   ├── observe/
│   │   ├── __init__.py
│   │   ├── logging.py           # Structured JSON logging
│   │   ├── costs.py             # Per-call cost tracking
│   │   ├── budget.py            # Hard caps + dry-run projection
│   │   └── metrics.py
│   └── utils/
│       ├── http.py
│       ├── retry.py
│       └── text.py
├── data/
│   ├── aeo.db                   # SQLite database
│   └── snapshots/               # Per-run crawl + response snapshots
│       └── {run_id}/
├── output/
│   ├── reports/                 # Client-ready PDFs
│   └── assets/                  # Generated remediation bundles
│       └── {domain}/
│           ├── llms.txt
│           ├── robots.txt
│           ├── AGENTS.md
│           ├── schema.json
│           ├── sitemap.xml
│           └── DEPLOY.md
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│       ├── sites/               # Snapshotted test sites
│       └── responses/           # Recorded LLM responses for replay
└── scripts/
    ├── seed_query_banks.py
    └── benchmark.py
```

---

## 7. Technical Stack

### Language & runtime
- **Python 3.12+** (use modern type hints, `match`/`case`, structural pattern matching where it clarifies)
- **uv** for dependency management

### Core libraries (pinned in pyproject.toml)
- `typer>=0.12` — CLI
- `pydantic>=2.7` — config, state, structured outputs
- `pydantic-settings>=2.3` — env/file config loading
- `sqlalchemy>=2.0` — ORM
- `alembic>=1.13` — migrations
- `langgraph>=0.2` — orchestration
- `crawl4ai>=0.8.6` — web crawling (note: v0.8.6 contains the litellm supply-chain fix; do not use earlier)
- `httpx>=0.27` — HTTP client
- `tenacity>=8.3` — retries
- `structlog>=24.1` — structured logging
- `rich>=13.7` — CLI formatting
- `jinja2>=3.1` — report templating
- `weasyprint>=62` — PDF generation
- `anthropic>=0.40` — Claude SDK
- `openai>=1.40` — GPT SDK
- `google-genai>=0.3` — Gemini SDK
- Perplexity via REST through `httpx` (no official SDK)
- `rapidfuzz>=3.9` — fuzzy matching for business name/NAP
- `lxml>=5.2` — HTML parsing
- `beautifulsoup4>=4.12` — HTML parsing fallback
- `playwright>=1.45` — required by Crawl4AI
- `tiktoken>=0.7` — token counting

### Dev / test
- `pytest>=8.2`
- `pytest-asyncio>=0.23`
- `pytest-cov>=5.0`
- `ruff>=0.5` — lint + format
- `mypy>=1.10` — type checking
- `vcrpy>=6.0` — record/replay HTTP for LLM call tests

### External services
- Anthropic API (Claude with web_search tool)
- OpenAI API (GPT with web search)
- Perplexity API (Sonar models with native grounding)
- Google AI Studio (Gemini with grounding)
- No vector DB needed for v1 (SQLite full-text search adequate)

---

## 8. Core Modules — Detailed Specifications

### 8.1 Crawl & Ingest (`crawl/`)

**Responsibility:** Fetch the target site, render JS if needed, persist a complete snapshot to disk, return a structured representation.

**Key behaviors:**
- Use Crawl4AI's `AsyncWebCrawler` with `prefetch=True` for URL discovery, then deep crawl with BFS to depth 3 by default (configurable per scan).
- Respect target site's robots.txt — but log when it blocks us (that's part of the audit signal).
- Identify as `AEO-Auditor/1.0 (+https://[your-agency].com/auditor)` with crawler attribution.
- Polite delay between requests (default 1s, configurable).
- Snapshot every fetched page to `data/snapshots/{run_id}/{domain}/{url_hash}/` containing: raw HTML, extracted markdown, headers, status code, timing, screenshot (optional).
- Capture render-mode comparison: fetch each page twice — once without JS (HTTP only), once with full browser render. The diff between these is critical AEO data (agents typically don't render JS).
- Extract and persist: title, meta tags, headings hierarchy, canonical URL, all internal/external links, all images with alt text, JSON-LD blocks, microdata, Open Graph tags.
- Output: `CrawlResult` Pydantic model with full page inventory and per-page metadata.

**Configuration knobs (per-scan overrides):**
- `max_depth: int = 3`
- `max_pages: int = 500`
- `concurrency: int = 5`
- `politeness_delay_ms: int = 1000`
- `respect_robots: bool = True`
- `enable_js_render: bool = True`
- `capture_screenshots: bool = False`

### 8.2 Audit Engine (`audit/`)

**Responsibility:** Run all AEO checkers against a crawled site, produce a 100-point score with per-check breakdowns.

**Checkers (each is a pure function taking `CrawlResult` → `CheckResult`):**

| Checker | Points | What it inspects |
|---|---|---|
| `robots_txt` | 10 | File exists; doesn't block GPTBot, ClaudeBot, PerplexityBot, Google-Extended, OAI-SearchBot; has explicit allow rules; references sitemap |
| `llms_txt` | 15 | File exists at root; conforms to llms.txt spec; has descriptive entries with token counts; includes priority sections |
| `agents_md` | 5 | AGENTS.md or CLAUDE.md present with project context |
| `ssr` | 15 | Critical content visible without JS execution; diff between JS-rendered and no-JS HTML is < threshold |
| `semantic_structure` | 10 | Proper heading hierarchy (single H1, no level skips); semantic HTML5 elements; clean markdown extraction |
| `token_budget` | 10 | Key pages fit within typical agent context windows (< 8K tokens preferred); flag bloated pages |
| `schema_org` | 15 | LocalBusiness or vertical-specific schema present; required properties populated (name, address, phone, hours, geo); valid JSON-LD |
| `sitemap` | 5 | sitemap.xml present and valid; referenced from robots.txt |
| `nap_consistency` | 10 | Name/Address/Phone consistent across homepage, contact page, footer, schema markup |
| `agent_permissions` | 5 | agent-permissions.json present (bonus — emerging spec, not yet widely adopted) |

**Each checker returns:**
```python
class CheckResult(BaseModel):
    checker_id: str
    points_earned: float
    points_possible: float
    status: Literal["pass", "warn", "fail"]
    findings: list[Finding]  # Specific issues with location, severity, remediation hint
    raw_evidence: dict  # What was actually inspected (for the report)
```

**Scoring composite:**
- Total 100 points across checkers (above sums to 100).
- Score thresholds: 0–30 = Critical, 31–60 = Poor, 61–80 = Adequate, 81–100 = Strong.

### 8.3 Simulation Engine (`simulate/`)

**Responsibility:** Run a query bank against multiple LLMs with web grounding enabled, capture raw responses and citations.

**Query bank construction** — `query_bank.py:build_query_bank(business, vertical, location) -> list[Query]`:
- Load vertical config from `config/verticals/{vertical}.yaml`
- Interpolate templates with business name, city, neighborhood, services
- Expand combinatorially across query shapes (direct, problem, comparative, longtail, branded)
- Default bank size: 40–80 queries per business

**Vertical config schema (YAML):**
```yaml
vertical: plumbing
display_name: Plumbing
schema_org_type: Plumber
nap_required: true
common_services:
  - water heater installation
  - drain cleaning
  - sewer line repair
  - emergency plumbing
query_templates:
  direct:
    - "best plumber in {city}"
    - "{city} plumber recommendations"
    - "emergency plumber {city} {neighborhood}"
    - "24 hour plumber near {city}"
    - "licensed plumber {city}"
    - "highest rated plumber {city}"
  problem:
    - "my water heater is leaking who do I call in {city}"
    - "burst pipe {city} weekend"
    - "sewer backup {city} emergency"
    - "low water pressure {city} plumber"
    - "clogged main drain {city}"
  comparative:
    - "compare plumbers in {city}"
    - "best rated plumber {city} {year}"
    - "{city} plumber prices comparison"
  longtail:
    - "tankless water heater installation {city}"
    - "trenchless sewer repair {city}"
    - "gas line plumber {city} permit"
    - "polybutylene pipe replacement {city}"
  branded:
    - "is {business_name} {city} legit"
    - "{business_name} reviews"
    - "{business_name} {city} phone number"
    - "{business_name} hours"
hallucination_check_facts:
  - phone_number
  - business_hours
  - services_offered
  - service_area
  - years_in_business
```

**Model interface (`models/base.py`):**
```python
class ModelClient(ABC):
    model_id: str
    cost_per_input_token: float
    cost_per_output_token: float

    @abstractmethod
    async def query(self, prompt: str, grounding: bool = True) -> ModelResponse:
        ...

class ModelResponse(BaseModel):
    model_id: str
    query: str
    response_text: str
    citations: list[Citation]
    grounded: bool
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    raw: dict  # Full provider response for audit
```

This abstraction is **non-negotiable**. It's how we swap to self-hosted vLLM later without touching simulation logic.

**Runner behavior:**
- Concurrent execution across queries × models (default concurrency: 5, configurable)
- Each query × model produces one `ModelResponse`, persisted immediately
- Retry on transient errors (tenacity, exponential backoff, max 3 retries)
- Hard fail on auth errors (don't burn budget retrying broken keys)
- Pre-flight budget check: estimate total spend before run, abort if exceeds cap or prompt user to confirm
- Snapshot full raw response to `data/snapshots/{run_id}/simulations/`

**Web grounding per model:**
| Model | Grounding mechanism |
|---|---|
| Claude (Anthropic) | `tools=[{"type": "web_search_20250305", "name": "web_search"}]` |
| GPT (OpenAI) | `tools=[{"type": "web_search_preview"}]` or Responses API with browsing |
| Perplexity | Native — use `sonar` or `sonar-pro` models, grounding always on |
| Gemini | `tools=[{"google_search": {}}]` |

### 8.4 Analysis Engine (`analyze/`)

**Responsibility:** Given a raw model response and the target business, produce structured analysis: did they appear, where, how, with what context, and what about competitors and hallucinations.

**Stage 1: Heuristic matching (`matcher.py`)**
- Fuzzy match (rapidfuzz, token_set_ratio ≥ 85) business name against response text
- Exact match canonical URL and common variants (with/without www, http/https, trailing slash)
- Exact match business phone number across common formats
- Match against business street address
- Output: `MatchResult` with confidence per signal

**Stage 2: LLM-as-judge (`judge.py`)**
- Provide the response, citations, target business profile, and matcher findings to an analysis model (Claude Sonnet 4.6 by default — accurate enough and cheaper than Opus)
- Use Anthropic structured outputs / Pydantic-validated JSON
- Prompt lives in `analyze/prompts/judge.md` (externalized, version-controlled, hot-swappable)

**Analysis output schema:**
```python
class QueryAnalysis(BaseModel):
    appeared: bool
    appearance_confidence: float  # 0.0–1.0
    rank: int | None  # If listed, 1-indexed position
    citation_type: Literal["source_link", "named_in_prose", "structured_listing", "implicit_reference", "none"]
    context_snippet: str  # Exact text describing this business
    context_accuracy: Literal["accurate", "outdated", "incorrect", "unverifiable"]
    sentiment: Literal["positive", "neutral", "negative", "none"]
    competitors_mentioned: list[CompetitorMention]
    hallucinations: list[Hallucination]
    judge_reasoning: str
    judge_model: str
    judge_cost_usd: float
```

**Stage 3: Hallucination detection (`hallucination.py`)**
- Compare claims the LLM made about the business (phone, hours, services, address) against ground truth from the crawl
- Each mismatch is a `Hallucination` — surfaces in the report as a remediation opportunity ("ChatGPT thinks your phone is 555-0000, it's actually 555-1234 — we can fix this")

**Stage 4: Cross-model agreement (`confidence.py`)**
- Roll up per-query analyses across all models
- High agreement = high confidence
- Disagreement = flag for human review in the report

### 8.5 Remediation Engine (`remediate/`)

**Responsibility:** Given audit findings and a fully-crawled site, generate the corrective assets ready for deployment.

**Generators:**

- **`llms_txt.py`** — produces a llms.txt conforming to https://llmstxt.org/ spec. Pulls page titles + descriptions from crawl, groups by site section, includes token counts per page. Prioritizes high-intent pages (services, contact, about) in the top section.

- **`robots_txt.py`** — preserves existing legitimate disallow rules (admin paths, cart, search). Removes blocks against AI crawlers. Adds explicit `Allow` rules for known AI bots. Adds `Sitemap:` reference.

- **`agents_md.py`** — generates an AGENTS.md with: business overview, service taxonomy, geographic service area, key URLs, NAP, hours, what queries this business is the right answer for. This file directly addresses agent context.

- **`schema_org.py`** — generates valid LocalBusiness JSON-LD (or vertical-specific subtype: Plumber, Dentist, HVACBusiness, LegalService). Uses crawled NAP, hours, geo. Validates against schema.org spec.

- **`sitemap.py`** — generates a clean sitemap.xml from crawled URL inventory with last-modified dates.

- **`deploy_instructions.py`** — generates a `DEPLOY.md` for the client's webmaster:
  ```
  Deployment Guide for {business_name}
  ====================================
  1. Upload `llms.txt` to: https://{domain}/llms.txt
  2. Replace existing robots.txt with the provided file at: https://{domain}/robots.txt
  3. Add the JSON-LD block from `schema.json` to the <head> of these pages: [list]
  4. Upload `sitemap.xml` to: https://{domain}/sitemap.xml
  5. Upload `AGENTS.md` to: https://{domain}/AGENTS.md
  Verification:
    - Visit https://{domain}/llms.txt — should return 200 with our generated content
    - Run `curl -A GPTBot https://{domain}/` — should return 200, not 403
    ...
  ```

**Asset versioning (`versioning.py`):**
- Every generated asset is hashed and stored with a version ID
- Database tracks which version is deployed to which client
- Supports rollback and future A/B testing

### 8.6 Diff Engine (`diff/`)

**Responsibility:** Compare two scans of the same site (typically before/after remediation) and produce a delta report.

- `score_diff` — per-check score changes
- `simulation_diff` — per-query, per-model visibility changes; computes lift metrics
- `visual` — chart data (matplotlib → SVG embedded in PDF) for the report

### 8.7 Reporting (`report/`)

**Responsibility:** Render client-ready PDF reports with consistent agency branding.

**Report types:**
- **Audit Report** — single scan, full audit findings, no simulation comparison
- **Visibility Report** — audit + simulation results, baseline
- **Remediation Report** — what we changed, why, and the asset bundle
- **Diff Report** — before/after comparison (the sales-closing asset)

**Structure (Jinja2 templates):**
- Cover page with business name, date, agency logo
- Executive summary (1 page, scannable)
- Audit findings with severity-coded issues
- Agent visibility heatmap (queries × models grid)
- Hallucination findings (what LLMs got wrong)
- Competitor landscape
- Remediation summary
- Appendix: raw query responses (optional, can be excluded for brevity)

**Generation:**
- Jinja2 → HTML → WeasyPrint → PDF
- All charts rendered as inline SVG, no external image deps
- Single output file per business, named `{domain}_{report_type}_{date}.pdf`

### 8.8 Orchestration (`orchestrate/`)

**LangGraph workflow:**

```
[start]
  ↓
[crawl] → snapshot to disk → DB
  ↓
[audit] → checker results → DB
  ↓
[simulate] → per-query responses → DB
  ↓
[analyze] → judge each response → DB
  ↓
[intel] → update competitor leaderboard → DB
  ↓
[remediate] → generate assets → filesystem → DB
  ↓
[report] → render PDF → filesystem
  ↓
[end]
```

**State schema (`state.py`):**
```python
class WorkflowState(BaseModel):
    run_id: str
    business: BusinessProfile
    vertical: str
    location: Location
    crawl_result: CrawlResult | None = None
    audit_result: AuditResult | None = None
    simulation_results: list[ModelResponse] = []
    analyses: list[QueryAnalysis] = []
    competitive_intel: CompetitiveIntel | None = None
    remediation_assets: RemediationBundle | None = None
    report_path: Path | None = None
    errors: list[WorkflowError] = []
    cost_total_usd: float = 0.0
```

**Checkpointing:** SQLite-backed LangGraph checkpointer. Every node writes state. `aeo resume {run_id}` picks up from the last successful node.

### 8.9 Persistence (`persist/`)

**SQLite schema (SQLAlchemy ORM, Alembic migrations):**

```python
# Businesses being audited
businesses(
    id: int PK,
    domain: str UNIQUE,
    name: str,
    vertical: str,
    city: str,
    state: str,
    country: str,
    phone: str,
    address: str,
    geo_lat: float | None,
    geo_lon: float | None,
    first_seen_at: datetime,
    metadata_json: JSON,
)

# Each top-level workflow run
runs(
    id: str PK,  # UUID
    business_id: int FK,
    workflow_status: enum,
    started_at: datetime,
    completed_at: datetime | None,
    cost_total_usd: float,
    config_snapshot_json: JSON,
)

# Crawl snapshots
crawls(
    id: int PK,
    run_id: str FK,
    snapshot_path: str,  # Filesystem path to snapshot dir
    pages_crawled: int,
    crawl_duration_ms: int,
    metadata_json: JSON,
)

# Audit results
audits(
    id: int PK,
    run_id: str FK,
    score_total: float,
    score_max: float,
    findings_json: JSON,
    completed_at: datetime,
)

# Individual checker results (denormalized for query speed)
check_results(
    id: int PK,
    audit_id: int FK,
    checker_id: str,
    points_earned: float,
    points_possible: float,
    status: str,
    findings_json: JSON,
)

# Every LLM call ever made (the longitudinal goldmine)
simulations(
    id: int PK,
    run_id: str FK,
    query: str,
    query_shape: str,
    model_id: str,
    response_text: str,
    citations_json: JSON,
    grounded: bool,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: int,
    raw_response_path: str,  # Path to full JSON snapshot
    run_at: datetime,
)

# Per-query analysis (judge output)
analyses(
    id: int PK,
    simulation_id: int FK,
    appeared: bool,
    appearance_confidence: float,
    rank: int | None,
    citation_type: str,
    context_snippet: str,
    context_accuracy: str,
    sentiment: str,
    judge_model: str,
    judge_cost_usd: float,
    judge_reasoning: str,
    full_analysis_json: JSON,
)

# Competitors mentioned in any response (the intel layer)
competitor_mentions(
    id: int PK,
    analysis_id: int FK,
    competitor_name: str,
    competitor_url: str | None,
    rank: int | None,
    context_snippet: str,
    vertical: str,  # Denormalized for fast leaderboard queries
    city: str,
)

# Hallucinations (LLMs saying wrong things)
hallucinations(
    id: int PK,
    analysis_id: int FK,
    claim_type: str,  # phone, hours, services, address, etc.
    llm_claim: str,
    ground_truth: str,
    severity: str,
)

# Generated remediation assets (versioned)
assets(
    id: int PK,
    business_id: int FK,
    run_id: str FK,
    asset_type: str,  # llms_txt, robots_txt, schema_org, etc.
    content: text,
    content_hash: str,
    version: int,
    generated_at: datetime,
    deployed_at: datetime | None,
)

# Reports generated
reports(
    id: int PK,
    run_id: str FK,
    report_type: str,
    file_path: str,
    generated_at: datetime,
)
```

**Snapshot storage on filesystem:**
- `data/snapshots/{run_id}/crawl/` — all HTML, markdown, headers
- `data/snapshots/{run_id}/simulations/{model}/{query_hash}.json` — full raw model responses
- `data/snapshots/{run_id}/analyses/{simulation_id}.json` — judge outputs

This separation (structured data in SQLite, raw blobs on disk) keeps the DB fast and queries cheap.

### 8.10 Observability & Cost (`observe/`)

**Logging:** `structlog` with JSON output. Every log line has `run_id`, `module`, `business_id` when applicable. Sink to `data/logs/{date}.jsonl`.

**Cost tracking (`costs.py`):**
- Every model call (simulation and judge) logs `cost_usd` to the simulation row
- Aggregate per-run cost in `runs.cost_total_usd`
- Daily and monthly cost summaries via CLI: `aeo costs --month 2026-05`

**Budget caps (`budget.py`):**
- `config/settings.toml` defines:
  ```toml
  [budgets]
  per_run_hard_cap_usd = 25.0
  per_batch_hard_cap_usd = 500.0
  daily_hard_cap_usd = 100.0
  ```
- Pre-flight: estimate spend (queries × models × avg cost) before running; abort if projected to exceed any cap
- In-flight: track running total; abort batch if cap breached
- `--force` flag overrides with explicit confirmation

**Dry-run mode:** `aeo scan --dry-run https://example.com` runs the full pipeline minus LLM calls; outputs the projected cost and the queries that *would* be sent.

---

## 9. The Query Bank — The IP

(See vertical YAML example in §8.3.) Treat this as a versioned data asset, not config. It evolves based on what surfaces clients. Plan to:

1. Bootstrap with the templates in §8.3 for the launch vertical.
2. After 20–50 simulations in a vertical, analyze which queries actually produced surfacing for *anyone* (signal) vs. queries where nobody surfaced (likely too generic or wrong shape).
3. Add a `aeo bank suggest --vertical plumbing` command that uses Claude to propose new query templates based on the corpus of customer phrasings observed in branded queries (the "is X legit" pattern reveals real customer language).
4. Version-control the bank in git; treat changes like schema migrations.

---

## 10. LLM-as-Judge Prompt (`analyze/prompts/judge.md`)

```markdown
You are an expert evaluator analyzing whether a specific local business appears
in an AI assistant's response to a customer query.

# Business being evaluated
Name: {business_name}
Website: {business_url}
Phone: {business_phone}
Address: {business_address}
Services: {business_services}

# Customer query
{query}

# AI response
{response_text}

# Citations from the AI response
{citations}

# Heuristic match findings
The system performed deterministic matching first. Results:
- Fuzzy name match score: {name_match_score} (0–100)
- URL exact match in citations: {url_match_bool}
- Phone match in response: {phone_match_bool}

# Your task
Evaluate the response and return a JSON object matching this schema:

{json_schema}

# Evaluation rules
1. "appeared" = true ONLY if this specific business (not a competitor with a
   similar name) is referenced. Distinguish "Joe's Plumbing" from "Joe Plumbing
   Co" — those are different businesses.
2. "rank" applies when the response presents a list or numbered options. If
   the business is mentioned but not in a list, rank = null.
3. "citation_type":
   - "source_link" → URL appears in citations or hyperlinks
   - "named_in_prose" → business name mentioned in the body text, no URL
   - "structured_listing" → appears in a comparison table or numbered list
   - "implicit_reference" → response paraphrases or quotes the business's
     content without naming it (rare but worth catching)
   - "none" → not present
4. "context_accuracy" — compare any factual claims in the response (phone,
   hours, services, address, years in business) against the ground truth
   provided above. Mark "incorrect" if a claim contradicts ground truth.
5. "competitors_mentioned" — list every other business named in the response,
   with their context.
6. "hallucinations" — for each factual claim about the target business that is
   wrong, list it: {claim_type, llm_claim, ground_truth}.
7. "judge_reasoning" — 2–3 sentences explaining your conclusion. Be specific.

Return ONLY the JSON object. No preamble.
```

---

## 11. CLI Specification

```bash
# One-off scan of a single business
aeo scan --url https://acme-plumbing.com \
         --vertical plumbing \
         --city "Denver" \
         --neighborhood "Highlands"

# Just the audit, no simulation (fast, cheap)
aeo audit --url https://acme-plumbing.com

# Just simulate (skip crawl/audit if recent results exist)
aeo simulate --domain acme-plumbing.com --queries 60

# Generate remediation assets only
aeo remediate --domain acme-plumbing.com

# Render report
aeo report --run-id {run_id} --type diff

# Batch process from CSV
aeo batch --input sites/denver-plumbers.csv \
          --concurrency 3 \
          --budget-cap 500.0

# Resume a failed run
aeo resume --run-id {run_id}

# Dry run (cost projection only)
aeo scan --url ... --dry-run

# Replay a past run (recompute analyses on existing simulations)
aeo replay --run-id {run_id} --rerun-stage analyze

# Inspect database
aeo show business --domain acme-plumbing.com
aeo show run --id {run_id}
aeo show costs --month 2026-05

# Competitive intel
aeo intel leaderboard --vertical plumbing --city Denver
aeo intel competitors --domain acme-plumbing.com

# Query bank management
aeo bank list --vertical plumbing
aeo bank suggest --vertical plumbing
aeo bank validate config/verticals/plumbing.yaml
```

**Input CSV format (`sites/denver-plumbers.csv`):**
```csv
domain,business_name,vertical,city,state,country,phone,address,services
acme-plumbing.com,Acme Plumbing,plumbing,Denver,CO,US,+13035551234,"123 Main St, Denver, CO 80202","water heater;drain cleaning;sewer"
denver-pros.com,Denver Pros Plumbing,plumbing,Denver,CO,US,+13035555678,"456 Oak Ave, Denver, CO 80203","emergency;commercial"
```

---

## 12. Configuration (`config/settings.toml`)

```toml
[paths]
data_dir = "./data"
output_dir = "./output"
snapshot_dir = "./data/snapshots"

[database]
url = "sqlite:///data/aeo.db"

[crawl]
max_depth = 3
max_pages = 500
concurrency = 5
politeness_delay_ms = 1000
respect_robots = true
enable_js_render = true
user_agent = "AEO-Auditor/1.0 (+https://your-agency.example/auditor)"

[simulate]
default_models = ["claude-opus-4-7", "gpt-5", "sonar-pro", "gemini-2.5-pro"]
concurrency = 5
max_retries = 3
default_query_count = 50

[analyze]
judge_model = "claude-sonnet-4-6"
judge_concurrency = 10

[budgets]
per_run_hard_cap_usd = 25.0
per_batch_hard_cap_usd = 500.0
daily_hard_cap_usd = 100.0

[report]
agency_name = "TBD"
agency_logo_path = "./assets/logo.svg"
primary_color = "#0A2540"
accent_color = "#00D4AA"

[i18n]
default_locale = "en-US"
```

Secrets in `.env` (loaded via `pydantic-settings`):
```
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
PERPLEXITY_API_KEY=
GOOGLE_API_KEY=
```

---

## 13. Operational Patterns

### Idempotency
- Re-running `aeo scan` on the same domain creates a new `run_id` but doesn't duplicate the business row.
- Re-running `aeo analyze --run-id X` overwrites previous analysis rows for that run (versioned in DB with `analyzed_at`).

### Retries
- Tenacity decorators on all external API calls: exponential backoff (2s → 60s), max 3 attempts.
- Auth errors (401, 403 from API providers) fail fast — never retry.
- Rate limit errors (429) honor `Retry-After` header.

### Caching
- Crawl results cached on disk by `(domain, max_depth, max_pages)` hash. Re-running a scan within 24h reuses the crawl unless `--fresh` is passed.
- Simulation responses are never cached (they're the time-sensitive ground truth) but they ARE all persisted, so re-running analysis on existing responses is free.

### Snapshot retention
- All snapshots retained indefinitely by default.
- `aeo prune --older-than 180d` for explicit cleanup later.

### Failure isolation
- A single business failure in a batch never stops the batch. Errors logged to `runs.errors_json`, batch continues.
- A single query/model failure in a simulation never stops the simulation. Other queries/models complete.

---

## 14. Testing Strategy

**Unit tests (fast, no external calls):**
- Every checker has fixtures of known-good and known-bad sites
- Matcher functions tested against edge cases (similar names, formatting variants)
- Query bank template expansion verified

**Integration tests (use VCR.py cassettes):**
- Full LangGraph workflow against a recorded site
- LLM calls replayed from cassettes, never live in CI
- Cost tracking validated against fixture data

**Manual smoke tests:**
- `scripts/benchmark.py` runs a known reference site through the full pipeline weekly, alerts if score drift > 5 points

**Coverage target:** 80% line coverage, 100% on `audit/checkers/` (the deterministic logic).

---

## 15. CLAUDE.md (Engineering Invariants)

Create `CLAUDE.md` at the repo root with these immutable rules for any AI assistant working on this codebase:

1. **No business logic in `cli.py`.** CLI only handles argument parsing and calls module functions. All logic in modules.
2. **No `try: except Exception: pass`.** Every exception is either handled meaningfully or propagated.
3. **No mutable default arguments. No `from x import *`.**
4. **All external calls use the `retry` utility from `utils/retry.py`. No raw `httpx` calls outside that module.**
5. **All LLM calls go through `simulate/models/` clients. No direct SDK calls elsewhere.**
6. **All persistence through SQLAlchemy ORM. No raw SQL except in migrations.**
7. **All Pydantic, no dataclasses for any data crossing module boundaries.**
8. **All prompts externalized to `.md` files. No prompt strings in Python.**
9. **All paths are `pathlib.Path`, never strings.**
10. **All datetimes UTC, ISO 8601, timezone-aware.**

---

## 16. Resource Index

### Critical Open Source Tools
| Tool | Purpose | URL |
|---|---|---|
| agentic-seo | AEO audit CLI (Addy Osmani, Google) — reference for our scoring rubric | https://github.com/addyosmani/agentic-seo |
| agent-skills | Production engineering skills for AI agents | https://github.com/addyosmani/agent-skills |
| web-quality-skills | Lighthouse / Core Web Vitals skills | https://github.com/addyosmani/web-quality-skills |
| Crawl4AI | LLM-friendly crawler (direct dependency) | https://github.com/unclecode/crawl4ai |
| Crawl4AI Cloud SDK | Hosted Crawl4AI (fallback option) | https://github.com/unclecode/crawl4ai-cloud-sdk |
| LibreCrawl | Open-source Screaming Frog alternative (reference for technical SEO checks) | https://github.com/PhialsBasement/LibreCrawl |

### Reference Reading (consume these in CLAUDE.md context)
| Resource | URL |
|---|---|
| Addy Osmani — AEO essay (canonical) | https://addyosmani.com/blog/agentic-engine-optimization/ |
| llms.txt spec | https://llmstxt.org/ |
| AGENTS.md format | https://agents.md/ |
| Evil Martians — LLM visibility | https://evilmartians.com/chronicles |
| Schema.org LocalBusiness | https://schema.org/LocalBusiness |
| Schema.org Plumber | https://schema.org/Plumber |
| OpenAI crawler overview | https://platform.openai.com/docs/bots |

### LLM SDK Documentation
| Provider | Docs |
|---|---|
| Anthropic (Claude + web_search tool) | https://docs.claude.com |
| OpenAI (browsing / web_search_preview) | https://platform.openai.com/docs |
| Perplexity (Sonar) | https://docs.perplexity.ai |
| Google Gemini (grounding) | https://ai.google.dev/gemini-api/docs |

### Library Documentation
| Library | Docs |
|---|---|
| LangGraph | https://langchain-ai.github.io/langgraph/ |
| Pydantic | https://docs.pydantic.dev |
| SQLAlchemy | https://docs.sqlalchemy.org |
| Typer | https://typer.tiangolo.com |
| WeasyPrint | https://doc.courtbouillon.org/weasyprint/ |
| Crawl4AI | https://docs.crawl4ai.com |

### Competitive Landscape (for awareness, not dependencies)
- Siteimprove Agentic Content Intelligence — https://www.siteimprove.com/
- Search Atlas — https://searchatlas.com/
- Frase — https://www.frase.io/
- Jasper — https://www.jasper.ai/

---

## 17. Definition of Done

The build is complete when:

1. A user can run `aeo scan --url https://example-plumber.com --vertical plumbing --city Denver` and receive, end to end:
   - A crawl snapshot on disk
   - An audit score and findings persisted to SQLite
   - 50+ simulation results across 4 models persisted with full responses
   - LLM-as-judge analyses for every simulation
   - Generated remediation assets (llms.txt, robots.txt, AGENTS.md, schema.json, sitemap.xml, DEPLOY.md) on disk
   - A polished PDF report in `output/reports/`
   - A cost report showing total spend under the run cap

2. `aeo batch sites/denver-plumbers.csv --concurrency 3` processes 50 sites overnight without manual intervention, producing 50 PDF reports and 50 asset bundles.

3. `aeo intel leaderboard --vertical plumbing --city Denver` returns the top-surfacing competitors in that market, accumulated from all prior runs.

4. `aeo resume --run-id X` correctly resumes a workflow interrupted at any node.

5. `aeo costs --month 2026-05` returns a clean monthly cost breakdown by model and by vertical.

6. Test suite passes with ≥80% coverage. Linting clean. Type checking clean.

7. A second developer (or another AI assistant) can clone the repo, run `uv sync && playwright install && aeo --help`, and start using it within 15 minutes.

---

## 18. Strategic Reminders

- **The query bank is the IP.** Treat it like a prompt library: versioned, reviewed, evolved deliberately.
- **The simulation history is the second moat.** Every run logged is a future competitive advantage. Never delete simulation data.
- **Build for the agency operator, not the engineer.** The reports are the deliverable. They must look professional enough to justify the flat fee on first sight.
- **Hallucinations are revenue.** When LLMs say wrong things about a client, that's a remediation conversation. Surface them prominently.
- **Module boundaries matter more than the CLI.** The API layer is coming. Don't let CLI conveniences leak into business logic.
- **Cost discipline now prevents existential surprises later.** Hard caps with override flags, not soft suggestions.
