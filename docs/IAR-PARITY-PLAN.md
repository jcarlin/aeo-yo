# Plan — Agent-Ready Audit Checkers (iAR Parity)

## Context

We compared our `aeo audit` output for `spot-onplumbing.com` against Cloudflare's
`isitagentready.com` report. The two tools have **complementary** but
**non-overlapping** coverage: iAR probes emerging *agent protocol* standards
(Markdown content negotiation, Web Bot Auth, Content Signals, MCP Server Card,
Agent Skills index, OAuth/OIDC discovery, WebMCP, commerce protocols), while our
audit scores *content surfaceability* signals (NAP consistency, schema.org, SSR,
semantic structure, token budget, llms.txt / agents.md presence, etc.).

A small-business agency selling AEO services needs a slice of iAR's coverage so
the audit report can speak to "is your site future-proof for agent traffic?"
without forcing the user to run two tools. Per the user's three scoping
decisions (recorded in conversation):

1. **Scope = Pragmatic 5**: Markdown negotiation, Content Signals in robots.txt,
   Web Bot Auth, MCP Server Card, Agent Skills index. Skip the OAuth / API
   Catalog / WebMCP / commerce-protocol checks — those target SaaS/API providers,
   not local services businesses.
2. **Bundle into the existing `aeo audit`**: new checkers register in the
   `CHECKERS` tuple alongside the existing 10. `MAX_SCORE` grows 100 → 119; band
   thresholds become percentage-aware so the rubric still degrades gracefully.
3. **Extend the Fetcher protocol**: add an optional `request_headers` kwarg and
   expose response headers via `RawFetch.headers` so Markdown negotiation works
   without an async-checker refactor.

The outcome is one bundled phase-style commit that lands 5 new checkers, 4
new `CrawlResult` fields, a small fetcher extension, and rescaled scoring.

---

## Architectural decisions (locked from the answers above)

| # | Decision | Rationale |
|---|---|---|
| A | All 5 checks consume **pre-fetched data on `CrawlResult`** (sync `check(crawl)` signature unchanged). | Matches existing pattern (`robots_txt`, `llms_txt` already work this way). Avoids async-checker refactor. |
| B | New `Fetcher.fetch` signature: `async def fetch(url, *, render, request_headers=None) -> RawFetch \| None`. | Backward-compatible default; only Markdown probe passes a non-None value. |
| C | `_fetch_auxiliary_files` returns `dict[str, AuxFile \| None]` instead of `dict[str, str \| None]`, where `AuxFile` carries body + status + headers. Body-only callers continue to access `.body`. | Markdown probe needs `Content-Type`; future probes (Web Bot Auth header inspection) get it for free. |
| D | New `MarkdownProbe` Pydantic model on `types/crawl.py` (`status_code`, `content_type`, `body_starts_with_markdown_signal`). The 3 well-known probes (Web Bot Auth, MCP Server Card, Agent Skills index) stash their raw body as `str \| None` on `CrawlResult` directly. | Markdown probe needs structured data; the JSON probes can be parsed by their checkers. |
| E | `scoring.MAX_SCORE` becomes computed (`sum(POINTS_POSSIBLE for c in CHECKERS)`), and `scoring.band_for` switches to percentage thresholds (`>80%` → Strong, `>60%` → Adequate, `>30%` → Poor, else Critical). | Future-proofs against further checker churn (Phase 5+ may add more). PRD §8.2 doesn't specify absolute numbers, only the four-band model. |
| F | Point allocations: Markdown nego = 4, Content Signals = 4, Web Bot Auth = 3, MCP Server Card = 4, Agent Skills index = 4. **Total new = 19 → MAX_SCORE = 119**. | Each check is binary-ish with one "partial credit" branch; 3-4 points keeps them in the same range as `agent_permissions` (5) and `sitemap` (5). |

---

## File inventory

### Create

**5 new audit checker modules** (`src/aeo/audit/checkers/`):
- `markdown_negotiation.py` — reads `crawl.markdown_negotiation`; pass when `content_type` starts with `text/markdown`. Partial credit (2/4) if the response is HTML but advertises a `Vary: Accept` header (server is aware of negotiation but didn't honor it).
- `content_signals.py` — parses `crawl.robots_txt_content` for `Content-Signal:` directive (per contentsignals.org / IETF draft). Score 1pt per declared signal (`ai-train`, `search`, `ai-input`) up to 3; +1 for syntactically valid `key=value` pairs. No file → 0pts, soft-warn.
- `web_bot_auth.py` — checks `crawl.web_bot_auth_directory_content` (raw body from `/.well-known/http-message-signatures-directory`). Pass = 200 with non-empty body parseable as JSON. Soft-warn if missing (emerging spec, like `agent_permissions`).
- `mcp_server_card.py` — checks `crawl.mcp_server_card_content`. Pass = valid JSON with `serverInfo` (name, version) AND `capabilities`. Partial (2/4) if file exists but missing required keys. Soft-warn if missing.
- `agent_skills_index.py` — checks `crawl.agent_skills_index_content`. Pass = valid JSON with `$schema` AND `skills[]` array where each entry has `name`, `type`, `description`, `url`, `sha256`. Partial credit for a partial schema. Soft-warn if missing.

**New Pydantic boundary type** (`src/aeo/types/crawl.py`):
- `class MarkdownProbe(BaseModel)` with `status_code: int`, `content_type: str`, `body_starts_with_markdown_signal: bool`, `vary_accept: bool`.
- `class AuxFile(BaseModel)` with `body: str`, `status_code: int`, `headers: dict[str, str]`. Wraps the existing aux-file payload (body-only consumers reach `.body`).

**Tests** (`tests/unit/audit/`):
- `test_markdown_negotiation.py` — table-driven over the 4 outcome shapes.
- `test_content_signals.py` — present/absent + valid/invalid + partial signal subsets.
- `test_web_bot_auth.py` — present + 404 + invalid JSON cases.
- `test_mcp_server_card.py` — valid card / partial / 404.
- `test_agent_skills_index.py` — valid index / partial / 404 / legacy-path fallback.

### Modify

| File | Change |
|---|---|
| `src/aeo/crawl/ingest.py` | (1) Extend `Fetcher` Protocol's `fetch` signature with `request_headers: dict[str, str] \| None = None`. (2) Extend `AUX_FILE_BASENAMES` to include the 3 new `/.well-known/...` paths, but parameterize so each entry knows its candidate-paths fallback list (MCP card has 3 candidates; Agent Skills has 2). (3) Modify `_fetch_auxiliary_files` to return `dict[str, AuxFile \| None]` and to do candidate-path fallback for the multi-path entries. (4) Add new `_probe_markdown_negotiation` async helper that issues a `GET /` with `Accept: text/markdown` and returns a `MarkdownProbe`. (5) In `crawl_site` (line ~125), call `_probe_markdown_negotiation` and wire the result + new aux bodies into the `CrawlResult` constructor. |
| `src/aeo/crawl/fetch.py` | Extend `HttpxFetcher.fetch`, `Crawl4AIFetcher.fetch`, `ProductionFetcher.fetch`, and `_httpx_fetch` with `request_headers` kwarg. Httpx implementation merges with `User-Agent`. Crawl4AI implementation passes `extra_headers` into `arun(...)`. |
| `src/aeo/types/crawl.py` | Add `MarkdownProbe` + `AuxFile` models. Add 4 new `CrawlResult` fields: `markdown_negotiation: MarkdownProbe \| None = None`, `web_bot_auth_directory_content: str \| None = None`, `mcp_server_card_content: str \| None = None`, `agent_skills_index_content: str \| None = None`. |
| `src/aeo/audit/runner.py` | Import the 5 new modules; append to `CHECKERS` tuple. |
| `src/aeo/audit/scoring.py` | `MAX_SCORE` becomes a function `max_score(checkers) -> float` (or accept as a parameter). `band_for(score, *, max_score)` becomes percentage-aware: `pct = score / max_score`; thresholds `> 0.80` / `> 0.60` / `> 0.30` mirror the original four bands. Update `run_audit` in `audit/runner.py` to pass `max_score`. |
| `tests/unit/audit/conftest.py` | Extend `make_crawl` with 4 new optional params (`markdown_negotiation`, `web_bot_auth_directory_content`, `mcp_server_card_content`, `agent_skills_index_content`). |
| `tests/unit/audit/test_scoring.py` (if it exists, or via in-place tests) | Add band-rescaling tests so the 81/100 → "Strong" and the percentage analog (97/119 → "Strong") both work. |
| `tests/integration/test_audit_e2e.py` | Update expected `score_max` to 119 (or `compute_max` dynamically); confirm 15 `CheckResult` rows appear. |
| `docs/PLAN.md` | Bump Phase 2 audit description to mention the 15 checkers + 119-pt scale. Add a Progress Log entry. |
| `src/aeo/web/streamlit/views/runs.py` | The audit-tab table renders `points_earned/points_possible` per checker — no change needed (works at any total). Optional: surface the new 5 with a divider labeled "Agent-readiness". |

### Not modified

- `src/aeo/persist/models.py` — `AuditRow.score_max` is already `Float`, accepts 119 trivially.
- `pyproject.toml` — no new deps; the standard library + httpx + existing crawl4ai cover everything.
- `tests/test_invariants.py` / `tests/test_no_stubs.py` — no new rules; new checkers must pass existing invariants.
- `src/aeo/observe/budget.py` — audit is free (no LLM calls); no cost-discipline ripples.

---

## TDD task ordering (strict)

Each task: write failing test → run → minimal implementation → green → commit.

1. **Task 1: AuxFile type + scoring rescale.** Tests: `make_crawl()` still constructs cleanly with all `None` aux fields; `band_for(95, max_score=100)` returns "Strong"; `band_for(112, max_score=119)` also returns "Strong"; `band_for(70, max_score=119)` returns "Adequate" (was "Adequate" at 70/100 too — rescaling preserves the rubric semantics for the 95-percentile case). Implementation: `AuxFile`, `MarkdownProbe` Pydantic models; refactor `scoring.MAX_SCORE` → `max_score(results)`; `band_for(score, *, max_score)`. Commit: `refactor(audit): percentage-aware band thresholds + AuxFile type`.

2. **Task 2: Fetcher extension.** Tests: an `HttpxFetcher` mock with `request_headers={"Accept": "text/markdown"}` echoes the header into the captured request; `_httpx_fetch` includes both headers in the dict it sends. Implementation: thread `request_headers` through the 4 implementations. Commit: `feat(crawl): Fetcher supports custom request headers`.

3. **Task 3: `_probe_markdown_negotiation`.** Tests: returns `MarkdownProbe(content_type="text/markdown", ...)` when the server honors negotiation; returns `vary_accept=True` when the response advertises `Vary: Accept` header but body is HTML; gracefully returns a "no probe" sentinel on network error. Implementation in `crawl/ingest.py`. Commit: `feat(crawl): markdown-negotiation probe`.

4. **Task 4: Extended `_fetch_auxiliary_files` with candidate-path fallback.** Tests: with a FileFetcher seeded only at `/.well-known/mcp.json`, the result for the `mcp_server_card` entry resolves to that path's content. With nothing seeded, returns `None`. Implementation: probe entries become `(name, candidate_paths)` tuples; the helper tries each path and stops on the first 200. Commit: `feat(crawl): well-known probes with candidate-path fallback`.

5. **Task 5: New `CrawlResult` fields wired through `crawl_site`.** Tests: a full crawl against `tests/fixtures/sites/wordpress_with_well_known/` populates all 4 new fields. Implementation: extend `crawl_site` to call the new probes and pass results to `CrawlResult(...)`. Commit: `feat(crawl): wire markdown_negotiation + 3 well-known fields into CrawlResult`.

6. **Task 6: `markdown_negotiation` checker.** Tests: 4 outcomes — markdown returned (pass 4), HTML with `Vary: Accept` (partial 2), HTML without `Vary` (warn 0), no probe (warn 0, soft-warn finding). Implementation under `src/aeo/audit/checkers/`. Wire into `CHECKERS`. Commit: `feat(audit): markdown-negotiation checker`.

7. **Task 7: `content_signals` checker.** Tests: 3 declared signals → 3 pts + 1 syntax = 4; partial subset → proportional; missing file → 0 + soft-warn; malformed → 0 + error finding. Implementation reads `crawl.robots_txt_content`. Commit: `feat(audit): Content-Signal directives in robots.txt`.

8. **Task 8: `web_bot_auth` checker.** Tests: present + valid JSON → 3 pts; present + invalid → 1 pt warn; absent → 0 + soft-warn (emerging spec). Commit: `feat(audit): Web Bot Auth directory presence`.

9. **Task 9: `mcp_server_card` checker.** Tests: valid (serverInfo + capabilities) → 4; partial → 2; missing → 0 soft-warn. Commit: `feat(audit): MCP Server Card discovery`.

10. **Task 10: `agent_skills_index` checker.** Tests: valid (schema + skills with sha256) → 4; partial (skills array exists but entries missing sha256) → 2; missing → 0 soft-warn. Commit: `feat(audit): Agent Skills index discovery`.

11. **Task 11: Integration + docs.** Tests: `test_audit_e2e.py` updated to expect 15 check rows + 119 max; band classification still maps correctly. PLAN.md Phase 2 entry mentions 15 checkers; new Progress Log entry. **Live verification** against `spot-onplumbing.com`: re-run `aeo audit --url https://www.spot-onplumbing.com/ --vertical plumbing --city "Round Rock" --state TX`. The 5 new checkers should all surface findings matching iAR's report (markdown nego fail, no Content-Signals, no Web Bot Auth, no MCP card, no Agent Skills). Commit: `feat(audit): iAR-parity agent-ready checkers (5 new, 119 max score)`.

---

## Verification (end-to-end)

```bash
# Unit tests for each new checker + the scoring rescale
uv run pytest tests/unit/audit/test_markdown_negotiation.py \
              tests/unit/audit/test_content_signals.py \
              tests/unit/audit/test_web_bot_auth.py \
              tests/unit/audit/test_mcp_server_card.py \
              tests/unit/audit/test_agent_skills_index.py \
              tests/unit/audit/test_scoring.py -q

# Existing audit + invariants must still pass
uv run pytest tests/unit/audit/ tests/integration/test_audit_e2e.py \
              tests/test_invariants.py tests/test_no_stubs.py -q

# Full sweep
make check

# Live verification — no LLM cost (audit phase only)
AEO_ENV=dev uv run aeo audit --url https://www.spot-onplumbing.com/ \
              --vertical plumbing --city "Round Rock" --state TX
# Expect: 15 check rows; markdown_negotiation/content_signals/web_bot_auth/
# mcp_server_card/agent_skills_index all fail; new score_max=119; existing
# Phase-2 scores unchanged (74.3-ish for the original 10 checkers).

# Streamlit visual check
make ui
# All Runs → inspect run → Audit tab now shows 15 rows.
```

**Manual gate:** Compare the resulting audit against the iAR report at
`https://isitagentready.com/spot-onplumbing.com` — every "Issue" iAR flags in
the Bot Access Control + Content + Discoverability categories should map to a
matching findings entry in our report.

---

## Critical files to read before execution

If executing from a fresh session:

- `docs/PLAN.md` Phase 2 section (lines 333-381) — original 10-checker design.
- `src/aeo/audit/runner.py` — `CHECKERS` tuple registration point.
- `src/aeo/audit/checkers/agent_permissions.py` — closest precedent for an "emerging-spec" soft-warn checker.
- `src/aeo/audit/checkers/robots_txt.py` — precedent for parsing the robots.txt content.
- `src/aeo/audit/scoring.py` — `MAX_SCORE` + `band_for` (refactor target).
- `src/aeo/crawl/ingest.py` lines 246-266 — `_fetch_auxiliary_files` (extension point).
- `src/aeo/crawl/fetch.py` lines 29-119 — three Fetcher implementations + `_httpx_fetch`.
- `src/aeo/types/crawl.py` lines 50-73 — `CrawlResult` (4 new fields land here).
- `tests/unit/audit/conftest.py` — `make_crawl()` (needs 4 new kwargs).

---

## Open follow-ups (not in scope)

- **Live live verification per checker**: ideally each new checker has a real-site test where a positive case exists somewhere on the web (e.g., Cloudflare's own site has Web Bot Auth + Content Signals). Defer to a follow-up cassette/fixture pass.
- **Remediation assets for the 5 new gaps**: Phase 6 will need new `remediate/*` modules to *fix* the gaps these checkers flag (`generate_content_signals_robots_block`, `generate_mcp_server_card_template`, etc.). Out of scope here; surface in the Phase 6 plan when it's written.
- **iAR's other 7 checks** (OAuth/OIDC, API Catalog, OAuth Protected Resource, WebMCP, x402, UCP, ACP, MPP): documented as deliberately out of scope for the SMB target. Can be re-evaluated if the platform expands to SaaS-vertical clients.
