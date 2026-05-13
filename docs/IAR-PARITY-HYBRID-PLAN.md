# Plan — Close the iAR-parity gap (hybrid: 5 checkers + MCP cross-validation)

> Supersedes the prior plan in this file (platform-detection fallback — that work has been
> implemented and tests are green). Once approved, this plan should be moved to
> `docs/IAR-PARITY-HYBRID-PLAN.md` per the project convention (plans live in `docs/`).

## Context

User audited `codedelivered.com` and saw a divergence between our tool and Cloudflare's "Is It
Agent Ready" (iAR) at `https://isitagentready.com/`:

| Tool | Score | Scoring lens |
|---|---|---|
| `aeo audit` | 60 / 100 | NAP consistency, schema.org, SSR, semantic, llms.txt, token-budget, sitemap, robots, agents.md, agent-permissions (10 checkers) |
| Cloudflare iAR | 25 / 100 | Markdown negotiation, Content Signals, Web Bot Auth, MCP Server Card, Agent Skills index, OAuth/OIDC, API Catalog, WebMCP, commerce protocols |

These are **complementary, not overlapping** — iAR scores agent-protocol surfaces; we score
content surfaceability. We have a written-but-unexecuted plan at `docs/IAR-PARITY-PLAN.md`
for the 5 most relevant iAR checks. **None of the 5 are implemented** — the existing checker
modules in `src/aeo/audit/checkers/` are still the original 10. That's why the audit didn't
catch what iAR caught.

We also confirmed that **iAR exposes an MCP server** at
`https://isitagentready.com/.well-known/mcp.json` with a `scan_site` tool over Streamable HTTP
(no auth, public). This makes a "cross-validation" mode cheap to implement.

User picked the **hybrid** path: build the 5 parity checkers (so our audit is self-contained
and offline-capable) **plus** an opt-in cross-validation against iAR's MCP (so we have a
regression signal whenever our scoring drifts from theirs).

---

## Part A — Build the 5 iAR-parity checkers (already designed)

**Do not duplicate the design here.** Follow `docs/IAR-PARITY-PLAN.md` as written:

- 5 new checkers (`markdown_negotiation`, `content_signals`, `web_bot_auth`,
  `mcp_server_card`, `agent_skills_index`) registered in `CHECKERS`
- `MAX_SCORE` 100 → 119, `band_for` becomes percentage-aware (>80% Strong / >60% Adequate /
  >30% Poor / else Critical)
- New Pydantic types: `MarkdownProbe`, `AuxFile` (`src/aeo/types/crawl.py`)
- `Fetcher` protocol gains `request_headers` kwarg (Markdown negotiation probe)
- `_fetch_auxiliary_files` returns `dict[str, AuxFile | None]` with candidate-path fallback
- Strict TDD task ordering (11 tasks) is in that plan

**Sequencing rule:** Part B cannot start before Part A is green (it has nothing to compare
against). Don't blur the two — finish A, run the full suite, commit, then move on.

---

## Part B — Opt-in iAR cross-validation checker (new design)

### B1. Decision summary

| # | Decision | Rationale |
|---|---|---|
| 1 | New checker `iar_cross_validation` registered alongside the others, but only when a flag is set | Uniform shape with the existing 15; matches the `agent_permissions`-style "soft-warn" precedent. Worth **0 points** — informational, doesn't move the score. |
| 2 | Opt-in via `aeo audit --cross-validate-iar` CLI flag (default off) | Avoids a runtime network dependency on iAR for the default audit path. Demo / sales flow stays offline-capable. |
| 3 | Talk MCP-over-HTTPS directly from `utils/http.py` + `utils/retry.py` — no new SDK dep | The `scan_site` call is a single JSON-RPC request. A ~80-line module beats pulling in `mcp` Python SDK. Per project invariant §15.4 all HTTP goes through the retry wrapper. |
| 4 | Cache iAR's raw response on `CrawlResult.iar_cross_validation_raw: str \| None` (only when the flag is set) | Mirrors the Part A pattern for the 3 well-known probe payloads — same persistence path, same null semantics. |
| 5 | Cross-validation produces three categories of finding: **agree** (we both flagged, or we both passed), **we-flagged-iAR-didn't**, **iAR-flagged-we-didn't** | The third category is the regression signal — it tells us our 5 parity checkers are missing something iAR catches. |
| 6 | 15-second hard timeout on the MCP call; on timeout / 5xx / network error, checker emits a single `warn` finding "iAR API unreachable" and the audit completes normally | Network failure for an opt-in checker must never fail the rest of the audit. |
| 7 | Live test of this checker is **manual-gated** (`LIVE=1`), not part of CI | Same precedent as `make live-record LIVE=1` for LLM cassettes. iAR's MCP server isn't a stable test dependency. |

### B2. Files (Part B only)

| File | Change |
|---|---|
| `src/aeo/audit/checkers/iar_cross_validation.py` | New checker module. Pure comparison logic; consumes pre-fetched `crawl.iar_cross_validation_raw` (matching the sync `check(crawl)` precedent). |
| `src/aeo/audit/iar_mcp.py` | New module: minimal MCP-over-HTTPS client. One function `async def scan_site(url, *, timeout) -> dict | None`. Wraps `utils/http.async_session` + `utils/retry.with_retries`. |
| `src/aeo/crawl/ingest.py` | When `cross_validate_iar=True` is threaded into `crawl_site`, call `iar_mcp.scan_site(url)` and stash the JSON on `CrawlResult.iar_cross_validation_raw`. Default `False` keeps everything else unchanged. |
| `src/aeo/types/crawl.py` | Add `iar_cross_validation_raw: str \| None = None` to `CrawlResult`. (Part A already adds 4 fields; this is the fifth.) |
| `src/aeo/audit/runner.py` | Conditional CHECKERS: take `cross_validate_iar: bool` kwarg; when true, append the cross-validation checker. Keeps default behavior unchanged. |
| `src/aeo/cli.py` | New `--cross-validate-iar/-x` flag on `aeo audit`. Per §15.1, parse-and-pass only. |
| `src/aeo/orchestrate/driver.py` | `run_audit` accepts the flag and routes it to `crawl_site` + the audit runner. |
| `src/aeo/web/streamlit/views/demo.py` | New checkbox in the phase-1 form: "Cross-validate against iAR (adds ~5s)" — wired through to `run_audit`. Off by default. |
| `tests/fixtures/iar_mcp/` | New: `scan_site_response_codedelivered.json` (captured once via `LIVE=1`) and `scan_site_response_strong.json` (a high-scoring site for the "we both pass" case). |
| `tests/unit/audit/test_iar_cross_validation.py` | Table-driven over the three finding categories + the unreachable case. Fixtures stub `iar_mcp.scan_site`. |
| `tests/integration/test_audit_iar_cross_validation_live.py` | Live smoke under `LIVE=1` only. Asserts the checker returns a result (not its contents). |

### B3. TDD ordering (Part B)

Each step: failing test → minimal impl → green → commit. **Do not start until Part A is fully merged and green.**

1. **Capture iAR MCP response fixture.** One-time `LIVE=1` script that calls iAR for two URLs (codedelivered.com, a high-scoring reference) and writes the raw JSON to `tests/fixtures/iar_mcp/`. Commit fixtures only — no code yet.

2. **`iar_mcp.scan_site` module.** Tests: mock `httpx` round-trip → returns parsed dict; mock HTTP 500 → returns `None`; mock timeout → returns `None`. Implementation: ~40 lines, uses `utils/http.async_session` + `utils/retry.with_retries`. Commit: `feat(audit): minimal iAR MCP client`.

3. **`iar_cross_validation` checker.** Tests fed off the captured fixtures: codedelivered → agreement on all 5 iAR-aligned checks (Part A flagged what iAR flagged); reference-strong site → agreement on passes; injected divergence → "iAR-flagged-we-didn't" finding; missing `iar_cross_validation_raw` → "iAR API unreachable" warn. Implementation: pure comparison over the parsed JSON shape. Commit: `feat(audit): iAR cross-validation checker (opt-in)`.

4. **Wire `cross_validate_iar` through `crawl_site` + `CrawlResult` + runner.** Tests: `make_crawl(cross_validate_iar=True)` populates `iar_cross_validation_raw`; default leaves it `None`. Commit: `feat(crawl): plumb cross_validate_iar flag end-to-end`.

5. **CLI flag.** Tests: `aeo audit --help` shows the flag; flag is parsed and passed to `run_audit`. Per §15.1 invariant tests (no logic in `cli.py`). Commit: `feat(cli): aeo audit --cross-validate-iar`.

6. **Streamlit checkbox.** No unit tests (UI), manual verification. Commit: `feat(ui): demo cross-validate checkbox`.

### B4. Verification

1. **Part A unit suite green** before Part B starts.
2. **Part B unit suite**: `uv run pytest tests/unit/audit/test_iar_cross_validation.py -v` — all four cases pass.
3. **Full sweep**: `make check` (or `uv run pytest tests/unit/ tests/integration/ tests/test_invariants.py tests/test_no_stubs.py`) stays green.
4. **Live smoke**: `LIVE=1 uv run pytest tests/integration/test_audit_iar_cross_validation_live.py` — asserts iAR reachable and the comparison produces a finding.
5. **End-to-end against the user's failing site**:
   ```bash
   AEO_ENV=dev uv run aeo audit --url https://www.codedelivered.com/ \
       --vertical software --city Austin --state TX --cross-validate-iar
   ```
   Expected: 15 own checkers + the cross-validation finding. The 5 parity checkers should flag the same gaps iAR flagged (no Markdown nego, no Content Signals, no Web Bot Auth, no MCP card, no Agent Skills). The cross-validation checker reports "5 agreements, 0 disagreements" — if it reports a disagreement, that's a regression signal worth investigating.

### B5. Out of scope

- **OAuth / API Catalog / WebMCP / commerce-protocol parity** (iAR's other 7 checks). Deliberately deferred — they target SaaS, not local-services SMBs.
- **Auto-fixing iAR's findings.** Remediation belongs to Phase 6 of the master PRD; out of scope for this plan.
- **Hosting iAR's MCP locally.** Free public access; no reason to mirror.
- **Switching the entire audit to iAR's MCP** (option 2 in the menu, rejected). We need offline-capable scoring + our own remediation hooks.

---

## Reuse / patterns to lean on

- `src/aeo/utils/http.py` (`async_session`) — Part B's MCP client uses this verbatim; do not add a new HTTP layer.
- `src/aeo/utils/retry.py` (`with_retries`) — required wrap per §15.4 invariant.
- `src/aeo/audit/checkers/agent_permissions.py` — closest precedent for an "opt-in / soft-warn" checker.
- `src/aeo/audit/checkers/robots_txt.py` — precedent for consuming a pre-fetched string field on `CrawlResult`.
- `tests/unit/audit/conftest.py` (`make_crawl`) — extend with `iar_cross_validation_raw` kwarg.
- Part A's `AuxFile` + `MarkdownProbe` types and the percentage-aware `band_for` (built in Part A) — Part B inherits the rescaled scoring without further changes.

## Critical files to read before execution

**Part A** (all listed in `docs/IAR-PARITY-PLAN.md` lines 158-171 — defer to that list).

**Part B specifically:**
- `src/aeo/utils/http.py` — confirm the `async_session` signature.
- `src/aeo/utils/retry.py` — confirm `with_retries` usage pattern.
- `src/aeo/audit/runner.py` after Part A — to know exactly where to gate the new checker.
- `src/aeo/orchestrate/driver.py` `run_audit` — to know the kwarg threading shape.
- `src/aeo/cli.py` audit subcommand — to keep §15.1 invariant intact.

## Open questions worth flagging during execution

- The iAR MCP `scan_site` response shape isn't formally documented in the linked sources. Capture step (B3.1) will pin down the exact schema; if it's unstable, fall back to scraping the HTML report from `https://isitagentready.com/<domain>` as a secondary source.
- "Disagreement" semantics: should "iAR flagged Web Bot Auth but our checker also flagged Web Bot Auth, just with a different points allocation" count as agreement or disagreement? Treat **same-finding-different-points** as agreement; only **presence/absence mismatch** counts as a disagreement. Document this in the checker docstring.
