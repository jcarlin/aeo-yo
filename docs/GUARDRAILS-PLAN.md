# Plan: AEO Invariant Guardrails — Prevent Drift Going Forward

## Context

The 2026-05-12 sweep (`docs/reviews/2026-05-12-python-quality-sweep.md`) surfaced 147 findings, 9 of them high-severity invariant breaches — drift from CLAUDE.md §15 rules that have been stated but not mechanically enforced. The fix is structural, not per-finding: turn the rules into tests so future code can't violate them silently.

Three changes ("A + B + D" from the prevention recommendation):
- **A.** New `tests/test_invariants.py` — AST + regex static checks for grep-able §15 rules.
- **B.** Tighten `pyproject.toml` ruff config to catch function-size drift.
- **D.** Add a "Common drift patterns" section to CLAUDE.md citing real anti-patterns from the sweep, so future Claude/human sessions see the concrete shape of the mistake.

Existing scaffolding to reuse (from exploration):
- `tests/test_no_stubs.py` — AST-based, parametrized, already wired into pre-commit + `make check`. **Extend this exact pattern.**
- `pyproject.toml` ruff already enables `E,W,F,I,B,UP,SIM,RUF,PIE,PT,C4,ASYNC,RET,TRY,BLE`. Only the `PLR0915` (function statement count) gap matters.
- Mypy strict is already on. No mypy work needed.
- `.pre-commit-config.yaml` runs pytest (unit + test_no_stubs); `tests/test_invariants.py` is picked up automatically if discovered by the unit test glob.

User chose **strict-now**: fix the 6 current violations as part of this work so the suite enforces real rules from day one.

## Approach

TDD-ordered, per the project's TDD-non-negotiable rule:
1. Write `tests/test_invariants.py` first. Run it. See 6 failures (5 `@dataclass`, 1 `httpx` — possibly a false-positive type annotation; also the `cli.py` loop rule will fire).
2. Fix violations one rule at a time. Loop each test to green before moving to the next.
3. Ruff config + CLAUDE.md update (not test-driven — config/docs).
4. End-to-end verify with `make check`.

## Steps

### 1. Write the invariant test suite (TDD step 1 — expect failures)

**File**: `tests/test_invariants.py` (new)

Follow the `test_no_stubs.py` pattern (AST-based, discovers `.py` files under `src/aeo/`, skips `__pycache__` + `migrations/`). One test per invariant; failures list `path:line` like `test_no_stubs`.

Tests to include:
- `test_no_dataclass` — AST scan for `ClassDef` decorators matching `dataclass` / `dataclasses.dataclass`. (§15.7)
- `test_no_raw_httpx_outside_utils` — regex `r"httpx\.(Client|AsyncClient)\(|httpx\.(get|post|put|delete|patch|head|request)\("`, allowlist `{src/aeo/utils/http.py, src/aeo/utils/retry.py}`. The `\(` anchor avoids type-annotation false positives. (§15.4)
- `test_no_naive_datetime` — regex `r"\bdatetime\.utcnow\("`. (§15.10)
- `test_pydantic_path_fields_not_str` — regex over Pydantic files (files containing `BaseModel`) matching `r"^\s+([a-z_]+_(path|dir|file)|filename):\s*str\b"`. (§15.9)
- `test_cli_no_loops` — AST scan: any `For` / `While` / `AsyncFor` node inside a `FunctionDef` in `src/aeo/cli.py` fails with "extract to renderer". (§15.1)

Failure format: `assert not violations, "<rule>:\n" + "\n".join(violations)` — same as `test_no_stubs.py`.

### 2. Fix violations (TDD step 2 — drive each test to green)

**Order: easiest first.**

**2a. `test_no_naive_datetime`** — 0 hits expected (clean). Verify green.

**2b. `test_no_raw_httpx_outside_utils`** — 1 hit. Locate first via `grep -rnE 'httpx\.(Client|AsyncClient)\(|httpx\.(get|post|put|delete|patch|head|request)\(' src/aeo/`. Likely an `httpx.AsyncClient(` instantiation outside `utils/http.py`. Replace with `aeo.utils.http.async_session()` or `async_client()`.

**2c. `test_pydantic_path_fields_not_str`** — multiple hits from sweep:
- `src/aeo/config.py:27-30` — `PathsConfig.data_dir/output_dir/snapshot_dir/log_dir`: `str` → `Path`. Pydantic v2 coerces TOML strings cleanly.
- `src/aeo/config.py:77` — `ReportConfig.agency_logo_path`: `str` → `Path`.
- `src/aeo/types/simulate.py:59` — `ModelResponse.raw_response_path`: `str` → `Path`.
- After changing `PathsConfig`, drop the redundant `Path(...)` wrappers in `src/aeo/paths.py` (lines 15-40 area). Reuse existing `_REPO_ROOT` / `settings.paths` accessors.

**2d. `test_no_dataclass`** — 5 hits in `crawl/`:
- `src/aeo/crawl/fetch.py:62` `Crawl4AIFetcher`, `:97` `ProductionFetcher`, and `HttpxFetcher` — convert from `@dataclass(slots=True)` to `pydantic.BaseModel` with `model_config = ConfigDict(arbitrary_types_allowed=True)` (needed for the `Fetcher` Protocol field on `ProductionFetcher`).
- `src/aeo/crawl/ingest.py:33` `RawFetch`, `:61` `FileFetcher` — convert similarly. `FileFetcher` has a `dict[str, Path]` field; `arbitrary_types_allowed=True` covers it.
- After converting, run `pytest tests/unit/crawl/ tests/integration/` to confirm no regressions in fetch/crawl tests (cassettes should still match — Pydantic dumps are JSON-equivalent for these shapes).

**2e. `test_cli_no_loops`** — 1 hit at `src/aeo/cli.py:130-135` (audit subcommand's `for cr in audit_result.check_results:` formatting loop). Also `cli.py:75-99` has the antibot conditional formatting block (not a loop, won't fail `test_cli_no_loops`, but addressed for §15.1 spirit).
- **New file**: `src/aeo/cli_render.py` with `render_crawl_result(result, console: Console) -> None` and `render_audit_result(result, console: Console) -> None`. Move both formatting blocks verbatim.
- **Edit**: `src/aeo/cli.py` — replace the inline formatting with `from aeo.cli_render import render_audit_result, render_crawl_result` and call. Inline-import (matches existing style at `cli.py:75, 111`).

### 3. Tighten ruff config (`pyproject.toml`)

Add to `[tool.ruff.lint]` `select`:
- `PLR0915` — too-many-statements (default 50). Catches the 50-LOC function findings from the sweep (`audit/checkers/llms_txt.py:27`, `robots_txt.py:30`, `schema_org.py:54`, `crawl/ingest.py:117`).
- `PLR0913` — too-many-arguments (default 5). Catches signature creep on driver functions.

If `PLR` triggers existing violations beyond the sweep's flagged set, add narrow per-file ignores in `[tool.ruff.lint.per-file-ignores]` with a comment pointing at the relevant finding to address later. Do NOT mass-ignore.

### 4. Add CLAUDE.md drift-patterns section

**Edit**: `CLAUDE.md` — append a new `## 6. Common drift patterns` section after `## 5. AEO Engineering Invariants`. Four sub-sections, each ~10 lines: wrong code → right code → 1-sentence "why this drifts." Cite the 4 high-severity invariant findings:
- §15.4 raw HTTP (cite `crawl/fetch.py` Apr 2026)
- §15.7 `@dataclass` at boundaries (cite `crawl/fetch.py`, `crawl/ingest.py`)
- §15.1 business logic in `cli.py` (cite `cli.py:101-135`)
- §15.9 path-shaped `str` fields (cite `config.py:27`, `types/simulate.py:59`)

Keep it tight — purpose is retrieval-quality context for future sessions, not a textbook.

### 5. Pre-commit / Makefile

`.pre-commit-config.yaml` already runs `pytest tests/unit` (or similar); `tests/test_invariants.py` is picked up automatically. **Verify** by reading the actual pytest invocation — if it's narrower (e.g., `tests/unit/`), add `tests/test_invariants.py` to the hook's files/args.

## Files

**New**:
- `tests/test_invariants.py`
- `src/aeo/cli_render.py`

**Modified**:
- `src/aeo/crawl/fetch.py` (dataclass → Pydantic ×3)
- `src/aeo/crawl/ingest.py` (dataclass → Pydantic ×2)
- `src/aeo/config.py` (paths str → Path ×5)
- `src/aeo/paths.py` (drop redundant Path wrappers)
- `src/aeo/types/simulate.py` (raw_response_path str → Path)
- `src/aeo/cli.py` (extract renderers)
- `pyproject.toml` (add PLR0915, PLR0913 to ruff select)
- `CLAUDE.md` (append §6)
- `.pre-commit-config.yaml` (only if pytest hook doesn't already glob `tests/test_invariants.py`)
- Possibly the one raw-httpx site (file located in step 2b)

## Verification

After each fix step:
- `pytest tests/test_invariants.py -v` → that specific test goes green.

End-to-end (after all steps):
1. `make check` (runs ruff + mypy + pytest) → all green.
2. `pytest tests/test_invariants.py -v` → 5/5 pass.
3. `pre-commit run --all-files` → green.
4. Spot-check the 5 invariant tests fail correctly when violated: temporarily add `@dataclass` to a test file, confirm `test_no_dataclass` fails with the right `path:line`, revert.
5. Read `CLAUDE.md` rendered to confirm the new §6 section is correctly placed and scannable.
6. Confirm no behavioral regressions: `pytest tests/integration/` (especially `test_cli_smoke.py` and the crawl/audit integration tests) green.

## Out of Scope

- The other 138 findings from the sweep — separate triage sessions per category.
- Hooks (`PostToolUse` invariant enforcement during agent sessions). Tier 2 of the recommendation; defer until we see how much A+B+D catches.
- Allowlist mechanism — not needed since user chose strict-now.
- Extending `test_invariants.py` to cover non-grep-able invariants (e.g., "all LLM calls go through `simulate/models/`" — would require import-graph analysis). Add later as those surfaces materialize.
- A persistent `.claude/agents/python-reviewer.md` subagent — separate decision; user's stance on one-shot still applies.

## Why this shape

- **TDD ordering** matches the project's "TDD non-negotiable" rule — the invariant tests literally drive the fix work.
- **Extending `test_no_stubs.py`** rather than inventing a parallel mechanism: same pattern, same place in pre-commit, same failure shape. Zero learning curve for future maintainers.
- **CLAUDE.md drift section as worked examples**: abstract invariants don't survive contact with new code; concrete "wrong/right/why" reduces the rate of recurrence in both Claude sessions and human PRs.
- **Strict-now with a small fix bundle** (~6 violations) is cleaner than carrying an allowlist that future contributors will treat as license.
- **Two ruff additions only** (`PLR0915`, `PLR0913`) — resist piling on. Confirm signal before adding more.
