# Plan v2 — Stop refusing unfingerprinted sites (architectural fix)

> Supersedes the v1 plan (signature-tweak approach). After four iterations on signatures, the
> error keeps recurring. This is the systematic-debugging "3+ fixes failed → architecture is wrong"
> pattern. The fix is structural: stop treating platform detection as a gate.
>
> Once approved, this should be moved to `docs/PLATFORM-DETECTION-FALLBACK-PLAN.md` per the
> project convention (CLAUDE memory: plans live in `docs/`).

---

## Context

**Symptom (recurring 4×):** `UnregisteredPlatformError: No registered crawl profile matched the page at https://spot-onplumbing.com/`. Each prior attempt added signatures (`wp-json`, `wpcloud`, etc.) — each new attempt finds another way the fingerprint fails. The site IS WordPress, but the rendered HTML Crawl4AI returns is post-processed enough that string-matching is fragile.

**Why the architecture is the problem, not the signatures.** Open Decision #5 (PRD §8) chose "refuse rather than ship garbage" for unknown platforms. That decision is wrong for this product. An audit of every consumer of `platform_id` and `PlatformProfile` (see Phase 1 findings below) shows:

| What I expected | What's actually true |
|---|---|
| Audit checkers branch on platform | They don't. Zero references to `platform_id` or `profile` in `src/aeo/audit/`, `src/aeo/simulate/`, `src/aeo/analyze/`. |
| Ground-truth extraction needs platform-specific selectors | `ground_truth.extract_business_facts` uses CSS selectors then **regex fallbacks** (`_PHONE_RE`, `_ADDRESS_HINT_RE`, `_HOURS_KEYWORDS`) — it works fine with empty selectors. |
| `raw_html` selectors are too narrow to be a default | They are already generic (`a[href^='tel:']`, `main`, `main ul li`) — built for the "hand-rolled HTML" case, which is exactly the fallback role. |
| `profile.wait_for` / `requires_js` matter for the rendered fetch | They're defined but **never read** by `crawl_site` — the fetcher is constructed without them at `crawl/ingest.py:178`. |
| `platform_id` is load-bearing for persistence | It's logged at `ingest.py:226`, stored on `CrawlResult.platform_id`, rendered for display at `cli_render.py:25`. Never branched on. |

So the gate guards nothing. Refusing a fingerprintless WordPress site loses us the audit and gains us no safety — the audit would have run fine using `raw_html`'s generic selectors and the regex fallbacks. The "garbage" the original decision was avoiding doesn't exist downstream.

The compounding `ValueError: session missing phase-1 fields` from the v1 plan still needs the demo-side fixes (already shipped in v1), but the root cause was always the gate.

## Recommended approach: demote detection from gate to hint

### 1. `detect_platform` never raises — returns `"raw_html"` as the unconditional last resort

File: `src/aeo/crawl/platforms.py`

- Remove the `raise UnregisteredPlatformError(...)` at the bottom of `detect_platform`. Replace with `return "raw_html"`.
- Keep the existing `_matches_fallback` logic so genuine hand-rolled HTML still classifies precisely; only the *unmatched-after-everything* path changes from raise to return.
- `UnregisteredPlatformError` stays defined in the module (still referenced by callers that may want to opt into strict mode later — see §4 below). Mark its docstring "deprecated for runtime use; retained for `--strict` callers."
- Keep the v1 broadened WordPress signatures (`wp-json` html_contains, `wpcloud` header_server_contains). They still make logging more accurate when WP is recognized — losing them isn't required by this plan, but they're not load-bearing either.

### 2. `ingest.py` logs a warning + dumps evidence when we fell back

File: `src/aeo/crawl/ingest.py`

- The v1 try/except around `detect_platform` becomes unnecessary (no exception to catch). Replace with: if `platform_id == "raw_html"` AND the page had a non-empty `<meta name="generator">` (i.e. *some* CMS we don't recognize), call the existing `_dump_unregistered_evidence` (rename → `_dump_no_fingerprint_evidence`) and `log.warning("crawl_no_platform_fingerprint", ...)`. Continue the crawl normally.
- The dump file naming changes from `_unregistered_dump.html` to `_no_fingerprint_dump.html` so it doesn't imply failure.

### 3. Tests invert from "must raise" to "must continue"

Files:
- `tests/unit/crawl/test_platform_detection.py:43-47` — `test_detect_platform_raises_on_unregistered` becomes `test_detect_platform_falls_back_to_raw_html`. Assert `detect_platform(html=...) == "raw_html"`.
- `tests/integration/test_crawl_e2e_fixtures.py:106-115` — `test_unregistered_platform_refuses_with_clear_error` becomes `test_unregistered_platform_falls_back_to_raw_html`. Assert `result.platform_id == "raw_html"` and `result.pages_succeeded >= 1`.
- Add a new fixture-based test asserting the demo's failing URL pattern (rendered HTML where wp-content has been stripped) crawls successfully end-to-end. Reuse `tests/fixtures/sites/wordpress_wpcloud/index.html` from v1 — drop the `wp-json` line from the fixture HTML so it specifically exercises the unconditional-fallback path, not the broadened signature.

### 4. Out of scope (deliberate non-goals)

- **No `--strict` CLI flag.** Could be added later if a batch QA mode needs it; not needed for the demo / sales path that's been breaking.
- **No new `generic` profile.** `raw_html` already serves this role; adding a sibling would just duplicate selectors.
- **No further signature tweaks.** The lesson here is to stop playing fingerprint whack-a-mole.
- **No changes to the v1 demo-retry fix.** `_can_retry`, query-param persistence, and the Crawl4AI `response_headers` capture all stay — they're orthogonal hardening, not part of this architectural change.
- **No revisiting Open Decision #5 elsewhere in the PRD.** Just the runtime behavior here.

## Critical files

| File | Change |
|---|---|
| `src/aeo/crawl/platforms.py` | `detect_platform` returns `"raw_html"` instead of raising; `UnregisteredPlatformError` retained but unused at runtime |
| `src/aeo/crawl/ingest.py` | Drop the try/except; warn + dump only when generator is present but unrecognized; rename helper to `_dump_no_fingerprint_evidence` |
| `tests/unit/crawl/test_platform_detection.py` | Invert the "must raise" assertion; add the rendered-WP-without-fingerprint case |
| `tests/integration/test_crawl_e2e_fixtures.py` | Invert the "must refuse" integration assertion |
| `tests/fixtures/sites/wordpress_wpcloud/index.html` | Trim out `wp-json` so it specifically exercises the fallback path |
| `docs/PLATFORM-DETECTION-FALLBACK-PLAN.md` | Move this plan into the repo per convention |

(Pre-existing v1 changes to `src/aeo/crawl/fetch.py`, `config/crawl_profiles.yaml`, and `src/aeo/web/streamlit/views/demo.py` stay as-is.)

## Reuse / patterns

- `_matches_fallback` (`platforms.py:106`) — keep; still useful for the `raw_html` precise match.
- `_dump_unregistered_evidence` (added in v1, `ingest.py`) — keep and rename; reuse from the warning path.
- `ground_truth.extract_business_facts` regex fallbacks (`crawl/ground_truth.py:103-126`) — already handle missing selectors; rely on them.

## Verification

1. **Unit**: `uv run pytest tests/unit/crawl/test_platform_detection.py -v` — inverted assertions + new fallback case all green.
2. **Integration**: `uv run pytest tests/integration/test_crawl_e2e_fixtures.py -v` — inverted "must continue" assertion green; other 9 cases stay green.
3. **No regressions**: `uv run pytest tests/unit/ tests/integration/` — full suite green; `tests/test_invariants.py` unaffected.
4. **Live demo**: `AEO_ENV=dev make ui` (after **restart** — Streamlit without watchdog caches stale code; this was the symptom of the last attempt) → demo `https://spot-onplumbing.com` (vertical=plumbing, city=Round Rock, state=TX). Expectations:
   - Crawl completes; `platform_id` is `"wordpress"` (matched via the v1 wp-json signature) **or** `"raw_html"` (matched by unconditional fallback). Either is success.
   - Audit shows findings rather than raising.
   - The `_no_fingerprint_dump.*` files appear under `data/crawls/spot-onplumbing.com/<run_id>/` iff the generator was non-empty and unmatched — useful telemetry, not failure.
5. **Demo retry**: separately verify the v1 fix still works (refresh while in failed state → Retry recovers or shows "Session expired"). Should not regress.

## Why this is the right call

- Four signature additions in a row failed for the same root cause (different WordPress sites render differently). The pattern is "fixes reveal new symptoms in different places" — the systematic-debugging skill's flag for *architectural* problems.
- The audit shows zero downstream consumers that would be harmed by a `raw_html` fallback.
- The user is running this in a demo / sales context where total operational failure ≫ false-positive accuracy issues.
- If a strict mode ever becomes useful (CI, batch QA), it can be added later as a flag without re-litigating this decision.
