# Python Code-Quality Sweep — `src/aeo/`

**Date:** 2026-05-12
**Scope:** all `.py` files under `src/aeo/` (55 files, ~5,340 LOC), committed + uncommitted
**Method:** 5 parallel reviewer subagents (one per module slice), findings merged + deduplicated
**Rubric:** CLAUDE.md §15 invariants + type completeness + DRY + refactor + WHY-comments + modern Python + dead code

## Stats

| Category | Count | High | Med | Low |
|---|---|---|---|---|
| invariant | 21 | 9 | 8 | 4 |
| type | 28 | 0 | 14 | 14 |
| dry | 21 | 1 | 14 | 6 |
| refactor | 32 | 0 | 17 | 15 |
| comment | 27 | 0 | 10 | 17 |
| modern | 9 | 0 | 1 | 8 |
| dead | 9 | 0 | 4 | 5 |
| **Total** | **147** | **10** | **68** | **69** |

Schema per finding: `- [category] [severity:H/M/L] [effort:S/M/L] \`path:line\` — description` + `Why:` + `Suggested:` lines.

---

## Top 5 Priority Fixes (cross-category)

Highest leverage / lowest effort. Each links back to a finding below.

1. **`src/aeo/observe/costs.py:73-90` — inclusive daily-window bug.** Uses `T23:59:59.999999` with `<=`; should be half-open `[start, start+1day)` to match the monthly aggregations on lines 100/117. Propagates into `check_daily_cap` (`observe/budget.py:115`). H/S. **See `invariant` → costs.py.**
2. **`src/aeo/crawl/fetch.py:44-47, 76-82` — raw HTTP calls bypass `with_retries`.** Both `_httpx_fetch` and `Crawl4AIFetcher.fetch` call the network without the project retry wrapper. Directly breaches §15 invariant #4 on the hottest code path. H/M. **See `invariant` → crawl/fetch.py.**
3. **`src/aeo/cli.py:75-99` + `101-135` — business logic in `cli.py`.** Result formatting, status-color mapping, and antibot branching live inline in subcommands. Breaches §15 invariant #1. Extract a `render_audit_result`/`render_crawl_result` helper. H/S. **See `invariant` → cli.py.**
4. **`src/aeo/crawl/fetch.py:62, 97`, `crawl/ingest.py:33, 61` — `@dataclass(slots=True)` on cross-boundary types.** `RawFetch`, `FileFetcher`, `HttpxFetcher`, `Crawl4AIFetcher`, `ProductionFetcher` all cross module boundaries. Breaches §15 invariant #7 (Pydantic-only at boundaries). H/S each. **See `invariant` → crawl/.**
5. **`src/aeo/config.py:27-30` + `types/simulate.py:59` — paths typed as `str`.** `PathsConfig` is the source-of-truth for path config and every field is a string; `paths.py` re-wraps in `Path(...)` to compensate. Breaches §15 invariant #9 at the most upstream point. H/S. **See `invariant` → config.py and types/.**

---

## Findings by Category

### Invariant drift (CLAUDE.md §15)

- [invariant] [severity:H] [effort:S] `src/aeo/observe/costs.py:73` — `aggregate_daily_cost` uses inclusive `T23:59:59.999999+00:00` end-of-day with `<=`
  - Why: Drops microsecond-final rows and risks double-counting against monthly windows that already use half-open `[start, start+month)` (lines 100, 117). Invariant #10 (correct UTC datetime semantics).
  - Suggested: Replace with `end = start + timedelta(days=1)` and `run_at < end`; mirrors the monthly pattern in the same file.
- [invariant] [severity:H] [effort:S] `src/aeo/observe/budget.py:115` — `check_daily_cap` inherits the inclusive-window bug from `aggregate_daily_cost`
  - Why: Cap enforcement drifts by the same microsecond gap; not a separate fix.
  - Suggested: Fixed transitively when `aggregate_daily_cost` is corrected.
- [invariant] [severity:H] [effort:M] `src/aeo/crawl/fetch.py:47` — `_httpx_fetch` calls `client.get(...)` directly, not wrapped in `with_retries`
  - Why: §15 invariant #4 — every external HTTP must use `aeo.utils.retry.with_retries`. Transient 5xx/429/timeouts now silently fail.
  - Suggested: Wrap the `await client.get(...)` in `with_retries(...)` from `src/aeo/utils/retry.py`.
- [invariant] [severity:H] [effort:M] `src/aeo/crawl/fetch.py:76` — `Crawl4AIFetcher.fetch` calls `crawler.arun(...)` with no retry wrapper
  - Why: §15 invariant #4 — Crawl4AI dispatches HTTP and is transient-prone (JS render flakes).
  - Suggested: Wrap `arun` via `with_retries(lambda: crawler.arun(...), ...)`; treat `result.success=False` as raisable to feed the retry loop.
- [invariant] [severity:H] [effort:S] `src/aeo/crawl/fetch.py:62` — `@dataclass(slots=True)` on `Crawl4AIFetcher` (cross-module type)
  - Why: §15 invariant #7 — Pydantic-only at boundaries; `Crawl4AIFetcher` is constructed in `cli.py:114` and `orchestrate/`.
  - Suggested: Convert to `pydantic.BaseModel` with `model_config = ConfigDict(arbitrary_types_allowed=True)`. Same applies to `HttpxFetcher` and `ProductionFetcher` (line 97).
- [invariant] [severity:H] [effort:S] `src/aeo/crawl/ingest.py:33` — `@dataclass(slots=True)` on `RawFetch`
  - Why: §15 invariant #7 — `RawFetch` is the contract returned by every `Fetcher`; crosses module + test boundaries.
  - Suggested: Replace with `pydantic.BaseModel` (`ConfigDict(extra="forbid")`).
- [invariant] [severity:H] [effort:S] `src/aeo/crawl/ingest.py:61` — `@dataclass(slots=True)` on `FileFetcher`
  - Why: §15 invariant #7 — consumed by tests and orchestration.
  - Suggested: Convert to `pydantic.BaseModel` with `arbitrary_types_allowed=True` for the `dict[str, Path]` field.
- [invariant] [severity:H] [effort:S] `src/aeo/cli.py:75-99` — `crawl` subcommand formats result inline (antibot branching, `console.print` with composed messages)
  - Why: §15 invariant #1 — `cli.py` must only parse args and dispatch; formatting is presentation business logic.
  - Suggested: Extract `render_crawl_result(result, console)` into a renderer module (e.g., `src/aeo/cli_render.py` or under `orchestrate/`); `cli.py` calls only `run_crawl(...)` then the renderer.
- [invariant] [severity:H] [effort:S] `src/aeo/cli.py:101-135` — `audit` subcommand computes `{"pass":"green",...}` status-color map and per-row formatting inline
  - Why: §15 invariant #1 — clearest violation in the slice; status→color is presentation logic.
  - Suggested: Extract `render_audit_result(result, console)`; same renderer module as above.
- [invariant] [severity:H] [effort:S] `src/aeo/config.py:27-30` — `PathsConfig` fields typed as `str`, not `Path`
  - Why: §15 invariant #9 — source-of-truth for path config; downstream `paths.py` re-wraps in `Path(...)` everywhere to compensate.
  - Suggested: Type each field as `Path`; Pydantic v2 coerces from TOML string transparently. Drop `Path(...)` wrappers in `paths.py`.
- [invariant] [severity:H] [effort:S] `src/aeo/types/simulate.py:59` — `raw_response_path: str` on `ModelResponse`
  - Why: §15 invariant #9 — boundary Pydantic model returning a filesystem path as `str`. `Asset.filename` and other models do this correctly with `Path`.
  - Suggested: Change to `raw_response_path: Path`.
- [invariant] [severity:M] [effort:M] `src/aeo/persist/models.py:100` — `CrawlRow.snapshot_path`, `SimulationRow.raw_response_path` (line 170), `AssetRow` paths, `ReportRow.file_path` (line 294) all `String` columns
  - Why: ORM-to-Python boundary returns `str` for semantic paths; every caller wraps in `Path(...)`.
  - Suggested: Add a `PathType` SQLAlchemy `TypeDecorator(impl=String)` that returns `Path` on load, or provide explicit `to_pydantic()` converters per model.
- [invariant] [severity:M] [effort:S] `src/aeo/config.py:77` — `agency_logo_path: str = "./src/aeo/report/assets/logo.svg"`
  - Why: §15 invariant #9.
  - Suggested: `agency_logo_path: Path = Path("./src/aeo/report/assets/logo.svg")`.
- [invariant] [severity:M] [effort:S] `src/aeo/types/audit.py:22` — `Finding.raw_evidence: dict[str, Any]` and `CheckResult.raw_evidence` (line 35) ship free-form dicts across boundaries
  - Why: §15 invariant #7 — boundary type leaks untyped data. Hot path (every checker emits evidence).
  - Suggested: Keep `dict[str, Any]` for now but document the contract in the docstring; consider a discriminated-union `RawEvidence` once checker outputs stabilize.
- [invariant] [severity:M] [effort:S] `src/aeo/crawl/fetch.py:47` — header `User-Agent` set manually instead of relying on `http_utils.async_session()` defaults
  - Why: `utils/http.py:27` already injects `User-Agent` from settings; manual override duplicates and risks divergence.
  - Suggested: Drop the `headers={"User-Agent": ...}` kwarg in `_httpx_fetch`.
- [invariant] [severity:M] [effort:M] `src/aeo/audit/runner.py:61` — `score_max=scoring.MAX_SCORE` hardcoded to 100.0, not derived from registered checkers
  - Why: If a checker's `POINTS_POSSIBLE` changes or one is dropped, persisted `AuditRow.score_max` silently diverges from reality.
  - Suggested: Derive `MAX_SCORE` from `sum(c.POINTS_POSSIBLE for c in CHECKERS)` in `scoring.py`, or assert equality at import time.
- [invariant] [severity:M] [effort:S] `src/aeo/cli.py:75, 111, 189` — inline `from aeo.crawl.fetch import ProductionFetcher` inside subcommands
  - Why: Fetcher construction is dependency wiring (orchestration concern), not arg parsing.
  - Suggested: Have `run_crawl`/`run_audit`/`resume_run` accept an optional `fetcher` defaulting to a factory in `orchestrate.driver`; CLI passes only user-provided args.
- [invariant] [severity:M] [effort:M] `src/aeo/observe/logging.py:46` — `log_path` computed once at configure time using `datetime.now(UTC).strftime('%Y-%m-%d')`
  - Why: A process started before UTC midnight keeps writing to the previous day's file indefinitely; observability bug.
  - Suggested: Custom `logging.Handler` that rotates by UTC date on emit, or document explicitly that processes are short-lived.
- [invariant] [severity:L] [effort:S] `src/aeo/orchestrate/workflow.py:95` — `# type: ignore[call-overload]` on `graph.add_node` with adjacent "overload set is too narrow" comment
  - Why: Comment exists; no further fix needed unless upstream LangGraph is patched.
  - Suggested: Link the upstream LangGraph issue inline if known.
- [invariant] [severity:L] [effort:S] `src/aeo/persist/migrations/versions/001_initial_schema.py:23` — autogenerated migration retains "please adjust!" boilerplate
  - Why: Invariant #6 allows raw SQL only here; the boilerplate suggests it was never reviewed line-by-line.
  - Suggested: Strip auto-gen comments; add a top-of-function WHY summarizing schema goals.
- [invariant] [severity:L] [effort:S] `src/aeo/utils/http.py:14` — `from aeo.config import settings` couples HTTP client construction to the import-time singleton
  - Why: Test overrides require monkeypatching the singleton.
  - Suggested: Inject `user_agent` via param (default `lambda: settings.crawl.user_agent`).

### Type completeness

- [type] [severity:M] [effort:S] `src/aeo/orchestrate/driver.py:75, 141-142` — `final["crawl_result"]` / `final["audit_result"]` dict-access on `Any`
  - Why: Loses Pydantic guarantees at the orchestration boundary; runtime `KeyError` is silent regression risk.
  - Suggested: `WorkflowState.model_validate(final)` then access typed attributes, or explicit `cast(WorkflowState, final)`.
- [type] [severity:M] [effort:S] `src/aeo/orchestrate/workflow.py:30, 36, 59` — `WorkflowNode = Callable[[WorkflowState], Awaitable[dict[str, Any]]]` returns `dict[str, Any]`
  - Why: Loses partial-state typing; nodes return arbitrary keys with no contract.
  - Suggested: Per-node `TypedDict` partial-update types (e.g., `CrawlNodeUpdate = TypedDict({"crawl_result": CrawlResult})`).
- [type] [severity:M] [effort:S] `src/aeo/audit/runner.py:11` — `types.ModuleType` for checker registry
  - Why: Loses every attribute hint (`checker.check(crawl)`, `POINTS_POSSIBLE`, `CHECKER_ID`); pyright/mypy cannot see drift.
  - Suggested: Define a `Checker` `typing.Protocol` in `src/aeo/audit/checkers/__init__.py`; type `CHECKERS: tuple[Checker, ...]`.
- [type] [severity:M] [effort:S] `src/aeo/audit/checkers/robots_txt.py:108` — return type `list[tuple[str, list[tuple[str, str]]]]`
  - Why: Opaque nested tuple used in three signatures; trivially mis-indexed without names.
  - Suggested: Define a private `RobotsGroup(user_agent: str, rules: list[tuple[Literal["allow","disallow"], str]])` NamedTuple/Pydantic in this module.
- [type] [severity:M] [effort:M] `src/aeo/audit/checkers/schema_org.py:134` — `_first_localbusiness_block` returns `dict[str, Any] | None`
  - Why: Stringly-typed access (`.get("name")`, `.get("telephone")`) at module boundary loses every LocalBusiness guarantee.
  - Suggested: Add `LocalBusinessBlock` Pydantic model in `src/aeo/types/crawl.py` (invariant #7 spirit).
- [type] [severity:M] [effort:S] `src/aeo/crawl/ingest.py:243` — `_fetch_auxiliary_files` returns `dict[str, str | None]`
  - Why: Brittle string-keyed lookups (`aux["robots.txt"]` at lines 230-234); aux keys aren't documented.
  - Suggested: Add `AuxiliaryFiles` Pydantic model in `src/aeo/types/crawl.py`; iterate `model_fields` to drive `AUX_FILE_BASENAMES`.
- [type] [severity:M] [effort:S] `src/aeo/crawl/ground_truth.py:56` — `_facts_from_jsonld` returns `dict[str, Any]`
  - Why: `BusinessFacts` already exists in `aeo.types.business`; `dict[str, Any]` forces `.get(...)` at lines 47-52.
  - Suggested: Return `BusinessFacts` directly; same for `_facts_from_selectors` (line 103).
- [type] [severity:M] [effort:S] `src/aeo/types/crawl.py:39` — `json_ld: list[dict[str, Any]]`, `microdata: list[dict[str, Any]]`
  - Why: Structured-data payloads cross to audit checkers as untyped dicts.
  - Suggested: Introduce `JsonLdNode = dict[str, Any]` alias with a documented contract, or model common shapes.
- [type] [severity:M] [effort:S] `src/aeo/types/simulate.py:61` — `raw: dict[str, Any]` provider-response blob with no schema
  - Why: Defeats Pydantic contract on `ModelResponse`.
  - Suggested: Document that it's an opaque audit blob never read by analysis logic, or split into provider-specific subtypes.
- [type] [severity:M] [effort:S] `src/aeo/persist/models.py:56, 78, 79, 103, 121, 143, 164, 213` — `Mapped[dict[str, Any]]` / `Mapped[list[dict[str, Any]]]` on JSON columns
  - Why: JSON columns are the boundary; `Any` here is exactly what invariant #7 tries to prevent.
  - Suggested: Type each JSON column as the corresponding Pydantic model (e.g., `Mapped[list[Finding]]`) with a custom `TypeDecorator` serializing via `model_dump()`.
- [type] [severity:M] [effort:S] `src/aeo/persist/models.py:142` — `status: Mapped[str]` for check_result (literal set `pass|warn|fail` lives only in inline comment)
  - Why: Drift between ORM-stored values and Pydantic `CheckStatus` Literal (`types/audit.py:9`) is silently possible.
  - Suggested: Enforce via `CHECK` constraint in migration, or use SQLAlchemy `Enum` column tied to the Literal set.
- [type] [severity:M] [effort:S] `src/aeo/types/analyze.py:62` — `QueryAnalysis.judge_model: str` unconstrained
  - Why: Model IDs are `Literal` in `simulate.py:49`; analogous constraint missing here.
  - Suggested: `judge_model: str = Field(min_length=1)` or extract a `ModelId` newtype with validation.
- [type] [severity:M] [effort:S] `src/aeo/observe/logging.py:27` — `_utc_isoformat(_: Any, __: str, event_dict: ...)` untyped positional placeholders
  - Why: Drops structlog processor signature; obscures `(logger, method_name, event_dict)` shape.
  - Suggested: Named params `logger: Any, method_name: str, event_dict: ...`.
- [type] [severity:M] [effort:S] `src/aeo/config.py:104` — `_deep_merge` uses `dict[str, object]`
  - Why: `existing: object` narrowed via `isinstance` to `dict[Any, Any]`, defeating recursive typing.
  - Suggested: Use `Mapping[str, Any]` parameters with a `TomlData` TypeAlias.
- [type] [severity:L] [effort:S] `src/aeo/audit/checkers/nap_consistency.py:137` — `_render_address(addr: Any)`
  - Why: Caller passes `block.get("address")` from `dict[str, Any]`.
  - Suggested: Narrow to `str | dict[str, Any] | None`.
- [type] [severity:L] [effort:S] `src/aeo/audit/checkers/agent_permissions.py:15` — `CHECKER_ID = "agent_permissions"`, `POINTS_POSSIBLE = 5.0` untyped
  - Why: Same pattern across 10 checker modules; would interlock with the `Checker` Protocol proposal.
  - Suggested: Annotate `CHECKER_ID: Final[str]` / `POINTS_POSSIBLE: Final[float]` across all checkers.
- [type] [severity:L] [effort:S] `src/aeo/audit/checkers/agent_permissions.py:54` — `f"...{exc.msg}."` embeds only `JSONDecodeError.msg`
  - Why: `lineno`/`colno` would be more useful for remediation.
  - Suggested: `raw_evidence={"line": exc.lineno, "col": exc.colno, "error": exc.msg}`.
- [type] [severity:L] [effort:S] `src/aeo/audit/checkers/llms_txt.py:64` — `_LINK_RE.findall` count includes inline-code link syntax
  - Why: False-positive entries in `raw_evidence`.
  - Suggested: Filter to lines starting with `-` or `*` per the llmstxt.org spec.
- [type] [severity:L] [effort:S] `src/aeo/crawl/ground_truth.py:78` — `_flatten_jsonld(data: Any) -> list[Any]`
  - Why: Loose `Any`; same logic duplicated at `crawl/parse.py:176`.
  - Suggested: Hoist to a shared `utils/jsonld.py`; tighten to `list[dict[str, Any] | list]`. **See DRY.**
- [type] [severity:L] [effort:S] `src/aeo/crawl/parse.py:41` — `soup.find("link", rel=lambda v: bool(v and "canonical" in v))`
  - Why: Bare `lambda` — `rel="alternate canonical"` and `rel=["canonical","alternate"]` need different handling.
  - Suggested: Extract a typed `_is_canonical_rel(v: Any) -> bool` helper.
- [type] [severity:L] [effort:S] `src/aeo/crawl/ingest.py:43` — `headers: dict[str, str]` in `RawFetch`
  - Why: Loses Set-Cookie duplicates and multi-valued CF headers.
  - Suggested: Optional — leave flat unless multi-value access needed; otherwise `httpx.Headers`.
- [type] [severity:L] [effort:S] `src/aeo/persist/snapshots.py:38` — `data: dict[str, Any] | list[Any]` for `write_json_atomic`
  - Why: Callers usually pass a Pydantic `model_dump()` result.
  - Suggested: Accept `BaseModel | dict[str, Any] | list[Any]` and call `model_dump()` internally.
- [type] [severity:L] [effort:S] `src/aeo/types/business.py:8` — `Location` has no class docstring (used in `WorkflowState`)
  - Suggested: One-line docstring matching `BusinessFacts` style.
- [type] [severity:L] [effort:S] `src/aeo/types/workflow.py:18` — `CompetitiveIntel.total_market_size: int = 0`
  - Why: Zero default conflates "missing data" with "no competitors observed".
  - Suggested: `int | None = None`.
- [type] [severity:L] [effort:S] `src/aeo/observe/costs.py:107, 126` — `model_id, total = row` row-tuple unpacking from `Row[Any, Any]`
  - Why: Static typing won't catch column reorders.
  - Suggested: Label columns via `.label(...)` and access `row.model_id`, `row.total`.
- [type] [severity:L] [effort:S] `src/aeo/observe/budget.py:29` — `BudgetExceeded.__init__` lacks `-> None` return
  - Suggested: Add `-> None`.
- [type] [severity:L] [effort:S] `src/aeo/config.py:90` — `env: Literal["prod","dev"]` duplicates the gate check at lines 128-130
  - Why: Drift risk between field Literal and runtime check.
  - Suggested: Define `Env = Literal["prod","dev"]` once and reuse.
- [type] [severity:L] [effort:S] `src/aeo/paths.py:50, 57` — `domain: str` / `model_id: str` with no validation
  - Why: `_safe_domain` silently accepts garbage; source-of-truth should fail loud.
  - Suggested: Add regex-validated wrapper or assert non-empty after sanitization.
- [type] [severity:L] [effort:S] `src/aeo/utils/text.py:33` — `sha256_short` rejects bytes; `sha256_hex` accepts both
  - Why: Adjacent-helper API inconsistency.
  - Suggested: `sha256_short(value: str | bytes, ...)`.
- [type] [severity:L] [effort:S] `src/aeo/utils/retry.py:38` — `operation: Callable[[], Awaitable[T]]` rejects strict `Coroutine` types
  - Suggested: Accept `Callable[[], Coroutine[Any, Any, T]] | Callable[[], Awaitable[T]]`, or document the constraint.

### DRY violations

- [dry] [severity:H] [effort:M] `src/aeo/audit/checkers/llms_txt.py:128` — `_status_from_points` duplicated across 7 checker modules with subtly different thresholds
  - Why: Scoring semantics live in multiple places; sitemap and llms_txt already diverge slightly. Regression-prone.
  - Suggested: Extract `status_from_points(earned, possible, *, pass_floor=0.95, warn_floor=0.6)` in `src/aeo/audit/scoring.py`; call from [`llms_txt.py:128`, `robots_txt.py:180`, `semantic.py:126`, `schema_org.py:181`, `ssr.py:94`, `token_budget.py:84`, `nap_consistency.py:176`, `sitemap.py:107`].
- [dry] [severity:M] [effort:M] `src/aeo/audit/checkers/agent_permissions.py:19` — "content missing → fail/warn CheckResult" boilerplate repeated ~15× across 10 checkers
  - Why: ~70 LOC of construction repetition; status / evidence-dict shape / severity diverge accidentally (e.g., `present` vs `page_count` keys).
  - Suggested: Helper `missing_result(checker_id, points_possible, *, message, hint, status="fail", severity="error")` in `audit/checkers/__init__.py` used by [`agent_permissions.py:21`, `agents_md.py:21`, `llms_txt.py:29`, `robots_txt.py:32`, `schema_org.py:56`, `sitemap.py:24`, `ssr.py:21`, `semantic.py:21`, `token_budget.py:27`, `nap_consistency.py:36`].
- [dry] [severity:M] [effort:S] `src/aeo/audit/persist.py:26` — `Finding` serialized two ways: outer summary uses `f.model_dump()` (line 26), per-row uses `json.loads(f.model_dump_json())` (line 49)
  - Why: Inconsistent JSON shape — `model_dump()` keeps `datetime`/`Path` as Python objects; the JSON round-trip emits strings. Downstream consumers see different types.
  - Suggested: Use `model_dump(mode="json")` at both sites in `src/aeo/audit/persist.py`.
- [dry] [severity:M] [effort:M] `src/aeo/audit/checkers/nap_consistency.py:103` — `_collect_phones`/`_collect_addresses`/`_collect_names` are near-identical iterators
  - Why: Same iteration over `crawl.pages[*].json_ld[*]`, different field/coercion.
  - Suggested: Extract `_collect_jsonld_field(crawl, key, coerce)` used by [`nap_consistency.py:103`, `:115`, `:127`].
- [dry] [severity:M] [effort:M] `src/aeo/crawl/ground_truth.py:78` — JSON-LD `@graph` flattening duplicated in `crawl/parse.py:176`
  - Why: Identical 8-line recursive flatten in two modules; drift risk.
  - Suggested: Extract `flatten_jsonld()` to a shared helper (new `src/aeo/utils/jsonld.py`); call from both sites.
- [dry] [severity:M] [effort:M] `src/aeo/crawl/ground_truth.py:128` — `_first_*_from_selectors` helpers share the same scaffold
  - Why: Same "iterate sels → narrow to Tag → normalize" preamble in `_first_phone_from_selectors`, `_first_address_from_selectors`, `_first_hours_from_selectors`, `_services_from_selectors`.
  - Suggested: Internal generator `_iter_selector_tags(soup, sels) -> Iterator[Tag]`.
- [dry] [severity:M] [effort:S] `src/aeo/persist/models.py:53, 71, 104, 122, 171, 214, 217, 276, 295` — `default=utcnow` + `DateTime(timezone=True)` repeated 9 times
  - Why: Easy to forget `timezone=True` on a new column (invariant #10 risk).
  - Suggested: `TimestampMixin` or `tz_now_column = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)` factory.
- [dry] [severity:M] [effort:S] `src/aeo/persist/models.py:75, 168, 209` — `Numeric(10, 6)` + `default=Decimal("0")` for USD cost columns repeated
  - Why: Precision drift risk; one mismatch breaks cost arithmetic.
  - Suggested: `UsdAmount = mapped_column(Numeric(10, 6), nullable=False, default=Decimal("0"))` factory.
- [dry] [severity:M] [effort:S] `src/aeo/orchestrate/driver.py:31` — `run_crawl` and `run_audit` share ~80% of body (domain/run_id/upsert/build state/build_graph/ainvoke/persist)
  - Why: Boilerplate compounds with every new phase.
  - Suggested: Extract `_start_run(...) -> (run_id, business_id, initial_state)` and `_invoke_graph(...)`; have `run_audit` reuse `run_crawl`'s crawl persistence path.
- [dry] [severity:M] [effort:S] `src/aeo/observe/costs.py:97, 114` — month-boundary computation duplicated verbatim between `aggregate_monthly_by_model` and `aggregate_monthly_by_vertical`
  - Why: Two copies of `end_year = start.year + (1 if start.month == 12 else 0)`.
  - Suggested: `_month_window(year_month: str) -> tuple[datetime, datetime]` helper.
- [dry] [severity:M] [effort:S] `src/aeo/observe/costs.py:56, 75, 95, 113` — local `from aeo.persist.models import ...` inside every aggregate function
  - Why: Duplicate imports — suggests a circular-import workaround that's undocumented.
  - Suggested: Hoist imports to module top with one-line WHY if circularity is real; otherwise just hoist.
- [dry] [severity:M] [effort:S] `src/aeo/cli.py:75-89, 111-125` — `ProductionFetcher.default()` + `asyncio.run(run_xxx(...))` repeated verbatim
  - Why: Identical 12-line skeleton; future phases will clone.
  - Suggested: Private `_run_pipeline(driver_fn, **kwargs)` helper, or have the driver own fetcher construction.
- [dry] [severity:M] [effort:S] `src/aeo/paths.py:15-40` — `data_dir`, `output_dir`, `snapshot_dir`, `log_dir`, `run_snapshot_dir`, `run_crawl_dir`, `run_simulations_dir`, `run_analyses_dir`, `assets_dir`, `reports_dir` repeat `p.mkdir(parents=True, exist_ok=True); return p`
  - Why: Same pattern in ~10 functions.
  - Suggested: Private `_ensure(p: Path) -> Path` helper.
- [dry] [severity:M] [effort:S] `src/aeo/utils/http.py:23-38` — `sync_client` and `async_client` are byte-identical except `Client` vs `AsyncClient`
  - Why: Same defaults; risk of drift.
  - Suggested: Factor `_client_kwargs(timeout)` dict; both constructors call it.
- [dry] [severity:L] [effort:S] `src/aeo/persist/models.py:65-67, 97-99, 115-117, 136-138, 152-157, 196-198, 234-236, 250-252, 267-272, 290-292` — every child table re-types `run_id`/`business_id` FK with `ForeignKey(..., ondelete="CASCADE"), nullable=False, index=True`
  - Why: 10 near-identical FK definitions; one missing `index=True` is invisible.
  - Suggested: `cascade_fk(target: str)` returning a `mapped_column` factory.
- [dry] [severity:L] [effort:S] `src/aeo/types/*.py` — `model_config = ConfigDict(extra="forbid")` repeated in 14 models
  - Why: Trivial forgetfulness produces silent contract drift.
  - Suggested: `class StrictModel(BaseModel): model_config = ConfigDict(extra="forbid")` in `types/__init__.py`; inherit.
- [dry] [severity:L] [effort:S] `src/aeo/crawl/antibot.py:39`, `src/aeo/crawl/platforms.py:135` — case-insensitive header lookup pattern in three places
  - Suggested: Hoist `header_get(headers, name) -> str | None` to `aeo.utils.http`.
- [dry] [severity:L] [effort:S] `src/aeo/crawl/antibot.py:16` — pre-compiled per-vendor signature tuples for CF vs DataDome
  - Why: Multiplies as vendors are added.
  - Suggested: Single `_DETECTORS: tuple[tuple[str, tuple[re.Pattern, ...]], ...]` table, single loop.
- [dry] [severity:L] [effort:S] `src/aeo/observe/budget.py:93-134` — `check_run_cap` / `check_daily_cap` / `check_batch_cap` share identical structure
  - Suggested: `_check(kind, already, projected, cap_value)` helper.
- [dry] [severity:L] [effort:S] `src/aeo/cli.py:53-72, 101-108, 186` — `--vertical` / `--city` / `--state` `typer.Option` repeated across `scan`, `crawl`, `audit`
  - Suggested: Module-level constants `VERTICAL_OPT = typer.Option(..., "--vertical", help="...")` reused.
- [dry] [severity:L] [effort:S] `src/aeo/config.py:160-171` — `available_providers` repeats secret-non-empty check 4×
  - Suggested: Iterate over `{"anthropic": self.anthropic_api_key, ...}` with an `_is_set` helper.

### Refactor candidates

- [refactor] [severity:M] [effort:L] `src/aeo/crawl/ingest.py:117` — `crawl_site` is ~120 LOC mixing 6 concerns (root fetch, antibot, platform detect, BFS, ground truth, aux files, result assembly)
  - Why: >50 LOC guideline; BFS body has 3+ levels of nesting; hard to test piecewise.
  - Suggested: Extract `_bfs_pages(...)` and `_build_blocked_result(...)`; `crawl_site` becomes a thin coordinator.
- [refactor] [severity:M] [effort:M] `src/aeo/audit/checkers/llms_txt.py:27` — `check()` is 90 LOC with three sequential scoring blocks mutating `points`/`findings`
  - Suggested: Decompose into `_score_h1`, `_score_links`, `_score_h2_plus_tokens` helpers, mirroring `_score_page` in `semantic.py`.
- [refactor] [severity:M] [effort:M] `src/aeo/audit/checkers/robots_txt.py:30` — `check()` is 75 LOC with parsing, AI-bot scoring, sitemap rule, and explicit-allow rule interleaved
  - Suggested: Decompose into `_score_ai_bots`, `_score_sitemap_directive`, `_score_explicit_allow` returning `(points, findings)`.
- [refactor] [severity:M] [effort:M] `src/aeo/audit/checkers/schema_org.py:54` — `check()` is 78 LOC inlining three rule branches plus NAP partial-credit math
  - Suggested: Extract `_score_nap(block)`, `_score_hours`, `_score_geo`.
- [refactor] [severity:M] [effort:M] `src/aeo/audit/checkers/robots_txt.py:146` — `_is_bot_blocked` mixes wildcard-group and bot-specific bookkeeping with four interacting flags
  - Why: Bot-specific `Allow: /foo` won't override `Disallow: /` the same way real crawlers do (only `value == "/"` triggers the override).
  - Suggested: Split into `_bot_specific_decision(bot, groups) -> Literal["allow","block","none"]` and apply wildcard only on `"none"`; table-driven unit tests.
- [refactor] [severity:M] [effort:S] `src/aeo/audit/runner.py` — `audit/checkers/__init__.py:1` documents a checker "protocol" (`CHECKER_ID`, `POINTS_POSSIBLE`, `check`) but it's enforced only via tuple registration in `runner.py:32`
  - Why: New checkers can omit `CHECKER_ID` silently.
  - Suggested: Define a `Checker` `typing.Protocol`; type `CHECKERS: tuple[Checker, ...]`. **Pairs with `type` finding on runner.py:11.**
- [refactor] [severity:M] [effort:S] `src/aeo/audit/persist.py:42` — two consecutive `session.flush()` calls (lines 40 and 52)
  - Why: First is needed for FK; second is unnecessary and pre-empts the caller's transaction boundary.
  - Suggested: Drop the second `session.flush()`.
- [refactor] [severity:M] [effort:S] `src/aeo/audit/checkers/nap_consistency.py:165` — `_values_consistent` is O(n²) in rapidfuzz calls; also requires all-pairs consistent (one outlier knocks everything to inconsistent)
  - Suggested: Compare each value against the first non-empty value (O(n)), or document the O(n²) tradeoff with a WHY comment.
- [refactor] [severity:M] [effort:S] `src/aeo/audit/checkers/ssr.py:83` — `_page_ssr_score` returns 0.0 when `no_js is None`
  - Why: `None` can mean "fetch failed" or "not included in no-JS pass" — penalizing 0pts overstates the SSR problem.
  - Suggested: Distinguish absent vs empty in `CrawlResult.no_js_pages` (`None` value vs missing key), or skip from average.
- [refactor] [severity:M] [effort:S] `src/aeo/audit/checkers/token_budget.py:69` — redundant `max(p.token_count for p in crawl.pages)` after `_band_score` already iterates pages once
  - Why: Tokenizer source (tiktoken? heuristic?) is also undocumented in module docstring.
  - Suggested: Track `max_tokens` in the existing loop; document the tokenizer source.
- [refactor] [severity:M] [effort:S] `src/aeo/audit/checkers/robots_txt.py:127` — `_directive` strips comments by splitting on `#`; `Sitemap:` URLs with `#fragments` would be truncated
  - Why: Edge case but worth noting.
  - Suggested: Add a one-line comment, or use a regex that respects URL syntax.
- [refactor] [severity:M] [effort:M] `src/aeo/crawl/ingest.py:72` — `FileFetcher.fetch` does two things (primary URL → index.html, secondary → aux-basename strip) in one branchy method
  - Suggested: Split into `_fetch_primary(url, render)` and `_fetch_aux(url)`; `fetch` dispatches.
- [refactor] [severity:M] [effort:M] `src/aeo/crawl/ingest.py:51` — `AUX_FILE_BASENAMES` drives three things (FileFetcher aux lookup, `_fetch_auxiliary_files` loop, final `CrawlResult` keyed reads) with hidden 1:1 coupling
  - Suggested: Explicit `AUX_BASENAME_TO_FIELD: dict[str, str]` mapping (or use the `AuxiliaryFiles` Pydantic model proposed under `type`).
- [refactor] [severity:M] [effort:S] `src/aeo/orchestrate/driver.py:92` — `run_audit` is 66 LOC mixing ID generation, ORM, state construction, graph invocation, persistence
  - Suggested: Split into `_setup_run`, `_invoke_pipeline`, `_persist_results` helpers reused with `run_crawl`. **Pairs with DRY finding on driver.py:31.**
- [refactor] [severity:M] [effort:M] `src/aeo/types/workflow.py:39` — `WorkflowState` is a 13-field god-object holding every phase's output
  - Why: Every new phase widens the surface; tests assert on it cumulatively; LangGraph node signatures couple to everything.
  - Suggested: Keep `WorkflowState` but extract per-phase sub-states (e.g., `CrawlPhaseOutput`); nodes return narrowly-typed deltas.
- [refactor] [severity:M] [effort:M] `src/aeo/persist/models.py:1` — 298-line single-file schema with 11 ORM classes and no ORM-to-Pydantic adapters
  - Why: Every consumer exposing a row across boundaries hand-rolls a dict; future invariant-7 drift is guaranteed.
  - Suggested: Add `persist/adapters.py` (or per-model `to_pydantic()` classmethods) returning matching `aeo.types.*` models.
- [refactor] [severity:M] [effort:S] `src/aeo/config.py:176` — `settings`/`api_keys` module-level singletons read disk at import time
  - Why: `load_settings()` raises `FileNotFoundError` on import; can't import `aeo.config` without TOML present (breaks tooling, partial test bootstraps).
  - Suggested: Lazy `@functools.cache`-backed `get_settings()` / `get_api_keys()` accessors; keep singletons as compatibility shims if needed.
- [refactor] [severity:M] [effort:S] `src/aeo/paths.py:15-82` — directory accessors have hidden mkdir side effect on every call
  - Why: Pure-looking `data_dir()` mutates the filesystem; surprising for callers that just want the path (logging, dry-run "would write to").
  - Suggested: Split into pure `data_dir()` and `ensure_data_dir()`, or mkdir once at startup.
- [refactor] [severity:L] [effort:S] `src/aeo/audit/checkers/schema_org.py:168` — `_has_geo_or_locality` "≥2 comma parts" heuristic treats `"Street, City"` and `"Street, Apt 2"` the same
  - Suggested: Drop the heuristic (only credit when structured `addressLocality` is present), or add a unit test documenting the intent.
- [refactor] [severity:L] [effort:S] `src/aeo/audit/checkers/semantic.py:92` — `_score_page` returns `(score, problems: set[str])` with magic strings `"h1"/"skip"/"body"`
  - Suggested: `Literal["h1","skip","body"]` set, or three booleans on a small Pydantic model.
- [refactor] [severity:L] [effort:S] `src/aeo/crawl/platforms.py:120` — `detect_platform` opens the fallback profile mid-loop then re-tests it after, with redundant `fallback_id`/`fallback_profile` pair
  - Suggested: Collect `fallbacks: list[PlatformProfile]` in one pass, then `next((p for p in fallbacks if _matches_fallback(p, html)), None)`.
- [refactor] [severity:L] [effort:S] `src/aeo/crawl/parse.py:36` — `parse_page` is a flat 20-line assembly returning a 15-field `PageSnapshot`
  - Suggested: Optional polish — accept current shape.
- [refactor] [severity:L] [effort:S] `src/aeo/crawl/fetch.py:111` — `ProductionFetcher.fetch` hides routing in a ternary
  - Suggested: Optional — explicit `if` for clarity.
- [refactor] [severity:L] [effort:S] `src/aeo/orchestrate/driver.py:170` — `resume_run` has nested `isinstance(final, dict)` + `isinstance(final["crawl_result"], CrawlResult)` defensive against contracts that should be guaranteed
  - Suggested: `WorkflowState.model_validate(final)` and let mismatch raise; document the `None` resume case.
- [refactor] [severity:L] [effort:S] `src/aeo/orchestrate/workflow.py:33` — `make_crawl_node` / `make_audit_node` are near-identical closure factories
  - Suggested: `_wrap_node(name, key, fn)` helper handling `bind_run_id` + log/return shape uniformly.
- [refactor] [severity:L] [effort:S] `src/aeo/persist/models.py:148` — `SimulationRow` has 17 columns mixing request/response/cost/storage
  - Suggested: Keep as one row (analytics requires the join cost otherwise); add a comment grouping the column blocks.
- [refactor] [severity:L] [effort:S] `src/aeo/persist/models.py:39` — `BusinessRow.metadata_json: dict[str, Any]` catch-all alongside named columns (phone, address, geo_lat, geo_lon)
  - Why: Dual-write risk.
  - Suggested: Document what belongs in `metadata_json` vs typed columns, or drop until needed.
- [refactor] [severity:L] [effort:S] `src/aeo/persist/db.py:17` — module-level `_engine`/`_SessionLocal` globals with `reset_engine()` for tests
  - Why: `get_engine(url)` silently mutates global state when called with a different URL.
  - Suggested: `functools.lru_cache(maxsize=4)` helper, or explicit `EngineRegistry` object held in `settings`.
- [refactor] [severity:L] [effort:S] `src/aeo/cli.py:29` — `_not_yet(phase, what)` always raises but is typed `-> None`
  - Suggested: `-> typing.NoReturn`.
- [refactor] [severity:L] [effort:S] `src/aeo/paths.py:90` — `_safe_domain` calls `_safe_filename` but strips schemes inline via `str.replace` (misses `HTTPS://`, ports, etc.)
  - Suggested: `urllib.parse.urlparse(domain).hostname or domain` then pass to `_safe_filename`.
- [refactor] [severity:L] [effort:S] `src/aeo/config.py:20` — `_REPO_ROOT = Path(__file__).resolve().parent.parent.parent` (three `.parent`)
  - Suggested: `Path(__file__).resolve().parents[2]` (still brittle); ideally honor `AEO_REPO_ROOT` env override for tests.
- [refactor] [severity:L] [effort:S] `src/aeo/utils/http.py:41` — `async_session` wraps `async_client` + standard `async with`
  - Why: `httpx.AsyncClient` already supports `async with async_client() as c:` directly.
  - Suggested: Remove `async_session`; document the pattern in the module docstring.

### Missing WHY comments

- [comment] [severity:M] [effort:S] `src/aeo/crawl/antibot.py:16` — `_CF_HTML_SIGNATURES` regex list has no per-pattern WHY
  - Why: Each pattern targets a specific Cloudflare surface (challenge platform / JS check / "Just a moment" title / footer link); antibot is exactly the "non-obvious reasons" case CLAUDE.md calls out.
  - Suggested: One-line `# matches <surface> circa 2024` next to each pattern.
- [comment] [severity:M] [effort:S] `src/aeo/crawl/antibot.py:60` — `status_code in (403, 503) and (cf_mitigated or is_cf_server)` no rationale for the status set
  - Suggested: `# 403 = Cloudflare hard block, 503 = challenge page served`.
- [comment] [severity:M] [effort:S] `src/aeo/crawl/antibot.py:79` — `if sig.search(html) and "captcha" in html.lower()` — the captcha co-requirement is an undocumented false-positive guard
  - Suggested: `# Require "captcha" to suppress mentions of DataDome on non-challenge pages (e.g., blogs)`.
- [comment] [severity:M] [effort:S] `src/aeo/audit/checkers/nap_consistency.py:156` — Phone normalization drops leading `1` only for 11-digit numbers (US-only, undocumented)
  - Why: Codebase otherwise has no US assumption baked in.
  - Suggested: Expand comment to "US-only normalization — i18n TODO", or accept a country code.
- [comment] [severity:M] [effort:S] `src/aeo/orchestrate/driver.py:160` — `resume_run` lacks WHY for `await graph.ainvoke(None, ...)`
  - Why: `None` input as resume signal is non-obvious LangGraph idiom.
  - Suggested: One-liner noting `None` input signals "load from checkpoint and continue".
- [comment] [severity:M] [effort:S] `src/aeo/observe/costs.py:56` — `aggregate_run_cost` joins `AnalysisRow → SimulationRow` to sum `judge_cost_usd` — the WHY (AnalysisRow has no `run_id` directly) is implicit
  - Suggested: One-liner: "judge_cost_usd lives on AnalysisRow which links to SimulationRow for run_id".
- [comment] [severity:M] [effort:S] `src/aeo/observe/budget.py:64` — `estimate_simple` defaults `avg_input_tokens=800, avg_output_tokens=600` without provenance
  - Why: PRD claims ≤20% estimation accuracy; defaults anchor that claim.
  - Suggested: Cite source ("measured run / PRD §X / cassette median").
- [comment] [severity:M] [effort:S] `src/aeo/utils/http.py:16` — `_DEFAULT_TIMEOUT` (10s connect, 30s read, 10s write/pool) has no WHY
  - Why: High blast-radius constants.
  - Suggested: Name the slowest-expected endpoint class (e.g., "30s read accommodates JS-rendered HTML fetches").
- [comment] [severity:M] [effort:S] `src/aeo/utils/retry.py:38` — backoff math (`multiplier=1, min=2, max=60`, 3 attempts) — docstring says "2→60" but actual sequence is `2s, 4s capped`
  - Why: Reader can't tell whether `multiplier=1` is intent or bug.
  - Suggested: Comment showing the resulting sequence and linking to PRD §13, or fix `multiplier` to match the docstring.
- [comment] [severity:L] [effort:S] `src/aeo/audit/checkers/sitemap.py:108` — `_status_from_points` "fail unreachable" WHY exists but the cross-checker divergence is the invariant-relevant fact
  - Suggested: Promote the WHY into the module docstring so future readers unifying `_status_from_points` (see DRY) see the constraint.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/ground_truth.py:33` — `_ADDRESS_HINT_RE` is dense with no example or US-centricity note
  - Suggested: `# Matches US-style "1234 Main St" / "55 Industrial Blvd"; misses PO boxes & non-numeric leads`.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/ground_truth.py:153` — `snippet.split("Phone")[0].split("Call")[0]` truncation has no WHY
  - Suggested: `# Address blocks often run into phone CTAs; cut at the first such marker`.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/platforms.py:106` — `_matches_fallback` `no_unknown_generator + gen and gen != ""` is confusing
  - Suggested: Simplify to `if requires.no_unknown_generator and _read_generator(html): return False` with a one-liner explaining the policy.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/platforms.py:79` — `@lru_cache(maxsize=4)` on `load_profiles(path=None)` has no WHY
  - Suggested: `# Cached so detect_platform() doesn't re-parse YAML on every page in a BFS crawl`.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/ingest.py:189` — BFS enforces `max_pages` twice (lines 174 and 195) with subtly different semantics
  - Suggested: Comment at line 195: `# Cap queue growth even if pages haven't all been fetched, to bound memory`.
- [comment] [severity:L] [effort:S] `src/aeo/crawl/snapshot.py:69` — pre-flight `missing` check is the §8.1/Risk R7 guarantee but the rationale is only in the module docstring
  - Suggested: One-liner above the check: `# Invariant: never write a CrawlRow that points at orphaned/missing blobs.`
- [comment] [severity:L] [effort:S] `src/aeo/persist/models.py:180` — `ix_simulations_longitudinal` composite index has a one-line WHY but the column order is load-bearing
  - Suggested: Extend comment: "leftmost-prefix supports per-business slice, then per-query, then per-model; do not reorder."
- [comment] [severity:L] [effort:S] `src/aeo/persist/models.py:282` — `UniqueConstraint("business_id", "asset_type", "version", ...)` lacks WHY
  - Suggested: "Each (business, asset_type) gets a monotonically increasing version; uniqueness is the deploy-idempotency guarantee."
- [comment] [severity:L] [effort:S] `src/aeo/persist/models.py:69` — `workflow_status` literal set `pending|running|completed|failed|resumed` exists only as inline comment
  - Suggested: Define `WorkflowStatus = Literal[...]` once in `src/aeo/types/workflow.py` and reference here.
- [comment] [severity:L] [effort:S] `src/aeo/persist/models.py:64` — `id: Mapped[str] = mapped_column(String(64), primary_key=True)  # UUID`
  - Why: WHAT comment; the WHY (run_id appears in CLI/paths) is missing.
  - Suggested: "String PK because run_id appears in filesystem paths and CLI args — avoid leaking auto-increment ints."
- [comment] [severity:L] [effort:S] `src/aeo/persist/db.py:30` — `connect_args={"check_same_thread": False}` for SQLite has no WHY
  - Why: Future "fix" could break production.
  - Suggested: One-liner: "Required because our session is created in a different thread than the engine (Typer async commands / pytest fixtures)."
- [comment] [severity:L] [effort:S] `src/aeo/persist/snapshots.py:1` — module docstring explains crash semantics but `write_blob_atomic` itself lacks a comment on `tmp_path.replace` being the atomic step
  - Suggested: One-liner above line 34: "rename within same dir is atomic on POSIX; do not refactor to a direct write."
- [comment] [severity:L] [effort:S] `src/aeo/orchestrate/driver.py:72, 138, 168` — `# type: ignore[assignment]` on `cfg: RunnableConfig = thread_config(run_id)` repeated 3× with no rationale
  - Suggested: One-line WHY at first occurrence: "LangGraph's RunnableConfig is a TypedDict; our nested dict is structurally compatible."
- [comment] [severity:L] [effort:S] `src/aeo/orchestrate/workflow.py:75` — `build_graph` docstring says "closes cleanly" but doesn't warn that `AsyncSqliteSaver` lifetime is bound to the `aiosqlite` connection
  - Suggested: One-liner: "saver borrows the connection; do not retain `graph` after exit".
- [comment] [severity:L] [effort:S] `src/aeo/observe/logging.py:35` — `_configured` global guard has no WHY for why double-configuration is unsafe
  - Suggested: "avoids duplicate handlers on test rerun / repeated imports".
- [comment] [severity:L] [effort:S] `src/aeo/cli.py:186` — `resume` raises `typer.Exit(code=1)`; `_not_yet` uses code=2; convention undocumented
  - Suggested: Module-level constants `EXIT_NOT_IMPLEMENTED = 2`, `EXIT_RUNTIME_FAILURE = 1`.
- [comment] [severity:L] [effort:S] `src/aeo/config.py:129` — `env not in ("prod","dev")` silently falls back to `"prod"`
  - Why: A typo `AEO_ENV=devv` silently runs prod settings (high impact given strict dev/prod budget caps).
  - Suggested: Either raise `ValueError(f"AEO_ENV must be 'prod' or 'dev', got {env!r}")` or comment WHY silent fallback is intentional.
- [comment] [severity:L] [effort:S] `src/aeo/utils/retry.py:59` — `# pragma: no cover - reraise=True should prevent this` is good; but line 61 `RuntimeError("unreachable: ...")` lacks the same pragma
  - Suggested: Add `# pragma: no cover` to line 61 with same rationale.

### Modern Python

- [modern] [severity:M] [effort:M] `src/aeo/persist/models.py:31` — `def utcnow() -> datetime: return datetime.now(UTC)` used as `default=utcnow`
  - Why: Future contributor writing `default=datetime.utcnow` (naive) won't be caught — no test enforces tz-awareness on columns.
  - Suggested: Keep the helper but add a unit test asserting `column.default.arg().tzinfo is not None` for every datetime column, or use `DateTime(timezone=True)` with `server_default=func.now()` for portability.
- [modern] [severity:L] [effort:S] `src/aeo/audit/runner.py:10` — `from datetime import UTC, datetime`; rest of codebase uses `timezone.utc`
  - Suggested: Standardize project-wide (either `datetime.UTC` or `timezone.utc`) for grep-consistency.
- [modern] [severity:L] [effort:S] `src/aeo/audit/checkers/robots_txt.py:111` — `current_ua: str | None = None` mutated via re-assignment in a loop
  - Suggested: Optional; consider state class only if the parser grows.
- [modern] [severity:L] [effort:S] `src/aeo/crawl/parse.py:122` — parallel-list accumulation with `seen: set[str]` for dedup
  - Suggested: `dict.fromkeys` for deduplication — clearer.
- [modern] [severity:L] [effort:S] `src/aeo/crawl/parse.py:148` — `_extract_images` / `_extract_jsonld` / `_extract_microdata` start with manual `isinstance(tag, Tag)` then `get()` chain
  - Suggested: `_tag_str(tag, attr) -> str | None` helper across `parse.py`; or `match/case` patterns.
- [modern] [severity:L] [effort:S] `src/aeo/crawl/politeness.py:67` — `defaultdict(asyncio.Lock)` creates a fresh `Lock` on every lookup
  - Why: Not a bug but easy to miss.
  - Suggested: WHY comment, or explicit `self._locks.setdefault(host, asyncio.Lock())`.
- [modern] [severity:L] [effort:S] `src/aeo/types/simulate.py:26` — `@cached_property` on a Pydantic v2 `BaseModel`
  - Why: Pydantic v2 `@computed_field` integrates with `model_dump()` and schema generation; `@cached_property` is not serialized.
  - Suggested: `@computed_field` + `@cached_property` (Pydantic v2 supports both decorators together).
- [modern] [severity:L] [effort:S] `src/aeo/observe/costs.py:97` — manual month rollover via conditional arithmetic
  - Suggested: `start + relativedelta(months=1)` (already transitive dep) inside the proposed `_month_window` helper.
- [modern] [severity:L] [effort:S] `src/aeo/cli.py:130` — `{"pass": "green", ...}.get(cr.status, "white")`
  - Why: Once relocated to renderer, `match cr.status:` would be more idiomatic.
  - Suggested: Use `match/case` post-extraction.
- [modern] [severity:L] [effort:S] `src/aeo/utils/retry.py:35` — `isinstance(exc, (httpx.ConnectError, httpx.ReadTimeout, httpx.PoolTimeout))` tuple form
  - Suggested: PEP 604 union: `isinstance(exc, httpx.ConnectError | httpx.ReadTimeout | httpx.PoolTimeout)`.
- [modern] [severity:L] [effort:S] `src/aeo/persist/snapshots.py:25` — `tempfile.NamedTemporaryFile(delete=False)`
  - Why: Python 3.12+ supports `delete_on_close=False` which is more explicit.
  - Suggested: Switch to `delete_on_close=False`.

### Dead / stub code

- [dead] [severity:M] [effort:S] `src/aeo/types/analyze.py:25` — `MatchResult` exported from `types/__init__.py`, referenced only by `tests/unit/test_types.py:212`
  - Why: No production callsite — likely Phase 4 placeholder.
  - Suggested: Confirm Phase 4 (analyze) consumer; remove if still unused after Phase 4.
- [dead] [severity:M] [effort:S] `src/aeo/types/diff.py:8` — `ScoreDiff` and `SimulationDiff` exported but no production callsite
  - Why: Likely planned for a `report diff` command.
  - Suggested: Confirm Phase 6 owner; drop if still unreferenced.
- [dead] [severity:M] [effort:S] `src/aeo/persist/snapshots.py:53` — `simulation_response_path` has no callsite outside this file
  - Suggested: Confirm intended Phase 3 consumer.
- [dead] [severity:M] [effort:S] `src/aeo/persist/snapshots.py:58` — `analysis_output_path` is unreferenced outside its declaration
  - Suggested: Confirm Phase 4 consumer.
- [dead] [severity:L] [effort:S] `src/aeo/audit/checkers/schema_org.py:129` — `_has_geo_or_locality(block)` invoked twice (lines 103, 129), the second only to populate `raw_evidence`
  - Suggested: Compute once into a local `has_geo = ...` before the if and reuse.
- [dead] [severity:L] [effort:S] `src/aeo/audit/checkers/agent_permissions.py:67` — `raw_evidence={"present": True, "parse_error": None}` on the pass path
  - Why: Inconsistent with other checkers' pass paths; bloats persisted JSON.
  - Suggested: Drop `"parse_error": None` on the pass branch.
- [dead] [severity:L] [effort:S] `src/aeo/crawl/fetch.py:115` — `__all__` excludes `_httpx_fetch`; the helper is called once
  - Suggested: Inline `_httpx_fetch` into `HttpxFetcher.fetch` (10 lines, used once).
- [dead] [severity:L] [effort:S] `src/aeo/crawl/ground_truth.py:24` — `_HOURS_KEYWORDS` / `_DAY_RANGE_RE` module-level but each used by one function
  - Suggested: Optional — co-locate next to `_first_hours_from_selectors`.
- [dead] [severity:L] [effort:S] `src/aeo/utils/__init__.py:1` — module docstring claims a policy but exports nothing
  - Why: Consumers import via `from aeo.utils.retry import ...`; this `__init__` exists only for the docstring.
  - Suggested: Either re-export public API (`from .retry import with_retries, ...`) or shorten the docstring.
- [dead] [severity:L] [effort:S] `src/aeo/observe/logging.py:24` — module-level `_configured = False` mutated via `global`
  - Why: Mutable singleton; consider `threading.Lock` if Phase 8 batch processes call concurrently.
  - Suggested: WHY comment; not blocking.

---

## Out of Scope (mentioned but not actioned)

- `tests/` directory (per scope choice: `src/aeo/` only) — tests typically have the worst type/DRY signal; recommend a future sweep.
- Acting on any finding — every fix is a follow-up session you triage by severity/effort. The Top 5 above is the recommended starting line.
- New skill / agent / hook scaffolding — you chose one-shot.

## How to read this report

- **Severity**: H = correctness or invariant breach; M = clear quality issue; L = polish.
- **Effort**: S = <15 min; M = 15-60 min; L = >60 min.
- **DRY findings with multiple sites** list the primary site in the header and additional sites in the `Suggested:` line.
- **File paths** are relative to repo root; `path:line` is jump-ready.
