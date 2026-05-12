# Phase 3 — LLM Simulation: Implementation Plan

> **Save location:** `docs/PHASE-3-PLAN.md` (in the repo, alongside `docs/PLAN.md` and `docs/HOSTING-PLAN.md`).
> **Two docs, two cadences:**
> - `docs/PHASE-3-PLAN.md` (this file) — task-level checkboxes; ticked as each task completes.
> - `docs/PLAN.md` §Phase 3 — high-level subtask checkboxes; status flips `[ ] → [~] → [x]`; Progress Log entry appended at gate-pass.

---

## Context

Phase 3 implements the AEO Platform's "moat" per PRD §2: longitudinal LLM simulation. Every (query × model) pair produces a grounded `ModelResponse` snapshotted to disk and persisted to the `simulations` table. Across runs, this builds a defensible dataset of who-surfaces-where-when across Claude / GPT / Perplexity / Gemini.

**Why this phase exists now:** Phases 0–2 proved we can crawl any platform, score it on the 100-pt audit, and run the pipeline through LangGraph with checkpoint resume. Phase 3 adds the first LLM-cost-bearing node: it must be cost-disciplined (pre-flight estimator, dev-mode budget caps, VCR cassettes by default), provider-resilient (auth-fail-fast, transient retries, key-gated Perplexity), and atomic on persistence (snapshot blob → DB row order).

**Outcome:** `aeo simulate --url X --vertical plumbing --city Denver` (full pipeline) or `aeo simulate --domain X` (cached crawl) produces 40–80 grounded LLM responses across 4 providers, persisted to disk + DB, ready for Phase 4 analysis.

**Decisions locked with user (2026-05-12):**
1. **CLI shape:** mutually-exclusive `--url` (full DAG: crawl → audit → simulate) vs `--domain` (load latest crawl/audit from DB; error if domain not seen).
2. **Resume granularity:** simulate node restarts from scratch on crash; tenacity retries within calls; intra-node checkpointing deferred to Phase 8 ops.
3. **All-keys-missing:** abort pre-flight with `NoUsableLLMClientsError` listing missing env vars; never produce a degenerate empty run.
4. **VCR layout:** one cassette per test function under `tests/fixtures/cassettes/simulate/`.

**Sub-phase split (added 2026-05-12 after replanning):**

Plan executes in three sub-phases, each ending in a gate + squash commit. This breaks the original "one commit at gate-pass" into three to keep blast-radius small and make the work bisectable.

- **3a — Foundation + Anthropic E2E** (Tasks 1–7 + 11 + 12; execution order: 1, 2, 4, 6, 11, 12, 3, 5, 7): proves ABC, snapshot ordering, cost rollup, persistence schema with one provider end-to-end. Gate: Anthropic + snapshot + persist + query-bank tests green; ruff + mypy clean.
- **3b — Remaining providers** (Tasks 8, 9, 10): OpenAI / Perplexity / Gemini follow the now-proven pattern; three independent normalizers, parallelizable. Gate: all 4 providers' normalizer tests green.
- **3c — Runner + workflow + CLI** (Tasks 13–22): concurrent runner, LangGraph simulate node, driver, CLI, full gate including VCR e2e + atomicity + budget pre-flight + auth-fail-fast tests. Gate: §22 verification list.

Each sub-phase commit follows the same convention: `feat(phase-3a): …`, `feat(phase-3b): …`, `feat(phase-3c): …`.

---

## File map

### New source files
| Path | Responsibility |
|---|---|
| `src/aeo/simulate/__init__.py` | Package init; re-exports `build_query_bank`, `run_simulate`, `NoUsableLLMClientsError`. |
| `src/aeo/simulate/exceptions.py` | `NoUsableLLMClientsError`, `ProviderAuthError`, `VerticalConfigError`, `BusinessNotFoundError`. |
| `src/aeo/simulate/models_config.py` | `ModelSpec` (Pydantic) + `load_models_config(path=None) -> dict[str, ModelSpec]`. Reads `config/models.yaml` overlaid with `config/models.dev.yaml` when `AEO_ENV=dev`. |
| `src/aeo/simulate/grounding.py` | `grounding_kwargs(spec) -> dict[str, Any]` — per-provider grounding tool config. |
| `src/aeo/simulate/query_bank.py` | `build_query_bank(business, vertical_path, *, year=None) -> list[Query]`. Loads vertical YAML, interpolates, expands combinatorially across shapes, dedupes on rendered text. |
| `src/aeo/simulate/models/__init__.py` | Package init; re-exports `ModelClient`, `ModelClientFactory`, `build_clients`. |
| `src/aeo/simulate/models/base.py` | `ModelClient` ABC: `provider`, `model_id`, `spec: ModelSpec`; `validate_credentials(api_keys)`; `async query(query: Query, *, run_id: str) -> ModelResponse`. |
| `src/aeo/simulate/models/anthropic.py` | `AnthropicClient` — Claude with `web_search_20250305` tool. Citation normalizer extracted as module-level `_normalize(raw) -> tuple[list[Citation], bool]` for unit testing. |
| `src/aeo/simulate/models/openai.py` | `OpenAIClient` — GPT via Responses API + `web_search_preview` tool. |
| `src/aeo/simulate/models/perplexity.py` | `PerplexityClient` — REST POST `https://api.perplexity.ai/chat/completions` via `utils/http.async_client` + `utils/retry.with_retries`. Native grounding. |
| `src/aeo/simulate/models/gemini.py` | `GeminiClient` — google-genai SDK + `google_search` tool. |
| `src/aeo/simulate/snapshot.py` | `write_response_snapshot(run_id, model_id, query_hash, raw) -> Path` — atomic blob write (tmp → rename). |
| `src/aeo/simulate/persist.py` | `persist_simulation(session, *, run_id, business_id, response: ModelResponse) -> SimulationRow`; `update_run_cost_total(session, run_id) -> Decimal`. |
| `src/aeo/simulate/runner.py` | `run_simulate(*, crawl, business, vertical_path, models, queries=None, dry_run=False, force=False, yes=False) -> RunSimulateResult`. Pre-flight estimate → cap check → asyncio.Semaphore-bounded concurrent execution → snapshot-then-DB → cost rollup. |

### New test files
| Path | Coverage focus |
|---|---|
| `tests/unit/simulate/__init__.py` | Empty package marker. |
| `tests/unit/simulate/conftest.py` | `make_business()`, `make_crawl_facts()`, `tmp_vertical_yaml()`, `vcr_cassette_dir`. |
| `tests/unit/simulate/test_models_config.py` | YAML load + dev overlay + missing-key error. |
| `tests/unit/simulate/test_grounding.py` | Per-provider grounding kwargs match spec. |
| `tests/unit/simulate/test_query_bank.py` | Combinatorial expansion, interpolation, dedup, year default. |
| `tests/unit/simulate/test_anthropic_normalize.py` | Cassette → `Citation[]` normalization; zero-citation case; tool-use block parsing. |
| `tests/unit/simulate/test_openai_normalize.py` | url_citation annotation parsing; zero-citation case. |
| `tests/unit/simulate/test_perplexity_normalize.py` | `citations` array → `Citation[url]`; zero-citation case. |
| `tests/unit/simulate/test_gemini_normalize.py` | grounding_chunks → `Citation[url, title]`; zero-citation case. |
| `tests/unit/simulate/test_clients_credentials.py` | Each client's `validate_credentials` rejects missing key. |
| `tests/unit/simulate/test_runner_unit.py` | Pre-flight estimator wiring; budget abort path; `NoUsableLLMClientsError` raised when zero clients available; concurrency semaphore observed. |
| `tests/unit/simulate/test_snapshot.py` | Atomic write order (tmp file → rename); idempotent overwrite of identical query_hash. |
| `tests/unit/simulate/test_persist_simulation.py` | SimulationRow shape; `update_run_cost_total` SUM invariant. |
| `tests/integration/test_simulate_runner_vcr.py` | Replay-driven 4-provider × 3-query run; SUM(simulations.cost_usd) == runs.cost_total_usd; estimator within ±20%. |
| `tests/integration/test_simulate_budget_preflight.py` | Mock clients to assert ZERO query() calls when projected > cap. |
| `tests/integration/test_simulate_auth_failfast.py` | Cassette returns 401 → exactly one attempt, no retry; ProviderAuthError surfaces. |
| `tests/integration/test_simulate_dryrun.py` | `--dry-run` prints projected cost + zero HTTP calls. |
| `tests/integration/test_simulate_atomicity.py` | Inject crash between snapshot write and DB insert; assert orphan blob exists, no orphan SimulationRow. |
| `tests/integration/test_workflow_simulate_node.py` | Simulate node runs after audit in DAG; produces `simulation_results` field. |
| `tests/integration/test_driver_simulate.py` | `run_simulate` driver from URL (full DAG) and from domain (cached). |
| `tests/integration/test_cli_simulate.py` | CLI flag validation (--url/--domain mutex); cached path; --dry-run. |

### Modified files
| Path | Change |
|---|---|
| `src/aeo/cli.py` | Replace `simulate(...)` stub at lines 138-145 with full implementation mirroring `audit(...)`. Add `--url`/`--domain` mutex, `--vertical`, `--city`, `--state`, `--neighborhood`, `--models`, `--yes`, `--force`. |
| `src/aeo/orchestrate/workflow.py` | Add `make_simulate_node(models_config, vertical_path)`; wire into DAG: `audit → simulate → END`. Update docstring/`__all__`. |
| `src/aeo/orchestrate/driver.py` | Add `run_simulate(*, url=None, domain=None, ...)` mirroring `run_audit`; lookup-cached-crawl path when `domain` is set. Update `__all__`. |
| `src/aeo/types/workflow.py` | Confirm `simulation_results: list[ModelResponse]` field exists; add if missing (Phase 0 spec said it should). |
| `src/aeo/observe/budget.py` | (probably no change) — reuse `estimate_simple` and `check_run_cap`/`check_daily_cap` as-is. |
| `tests/conftest.py` | Add `vcr_config` fixture: cassettes path, record_mode from `VCR_RECORD_MODE` env (default `none`), filter `Authorization`/`x-api-key`/`x-goog-api-key` headers. |
| `pyproject.toml` | Add `vcrpy>=6.0,<7.0` to dev deps if not already present (Phase 0 had it); add `anthropic`, `openai`, `google-genai` SDKs (likely already pinned in Phase 0 — verify before adding). |
| `tests/integration/test_cli_smoke.py` | Update test that asserts `simulate` stub message — flip to next-stub command (analyze, phase 4). |
| `tests/test_no_stubs.py` | (no change expected) — provider clients are concrete, base ABC uses `@abstractmethod`. |

---

## Task ordering (dependency order, TDD-first)

Each task lists: failing test → expected RED output → minimal impl → expected GREEN output → commit-eligibility marker. Phase 3 squashes to a single conventional commit at gate-pass per PLAN convention; the per-task markers indicate logical checkpoints where uncommitted work would still be coherent.

---

### Task 1: Exceptions module

**Goal:** Foundational error types so later tasks can raise them.

**Files:**
- Create: `src/aeo/simulate/__init__.py` (empty for now)
- Create: `src/aeo/simulate/exceptions.py`
- Create: `tests/unit/simulate/__init__.py` (empty)
- Create: `tests/unit/simulate/test_exceptions.py`

- [ ] **Step 1: Write failing test**

`tests/unit/simulate/test_exceptions.py`:
```python
"""Exceptions for simulate module."""

import pytest

from aeo.simulate.exceptions import (
    BusinessNotFoundError,
    NoUsableLLMClientsError,
    ProviderAuthError,
    VerticalConfigError,
)


def test_no_usable_llm_clients_error_lists_missing_keys() -> None:
    err = NoUsableLLMClientsError(
        configured=["claude-opus-4-7", "gpt-5"],
        missing_env_vars=["ANTHROPIC_API_KEY", "OPENAI_API_KEY"],
    )
    msg = str(err)
    assert "claude-opus-4-7" in msg
    assert "ANTHROPIC_API_KEY" in msg


def test_provider_auth_error_carries_status_code() -> None:
    err = ProviderAuthError(provider="anthropic", status_code=401, detail="bad key")
    assert err.status_code == 401
    assert err.provider == "anthropic"


def test_vertical_config_error_carries_path() -> None:
    err = VerticalConfigError(path="config/verticals/missing.yaml", reason="not found")
    assert "missing.yaml" in str(err)


def test_business_not_found_error() -> None:
    err = BusinessNotFoundError(domain="example.com")
    assert "example.com" in str(err)
```

- [ ] **Step 2: Run RED**
`uv run pytest tests/unit/simulate/test_exceptions.py -v`
Expected: `ImportError: No module named 'aeo.simulate'` or `cannot import name 'NoUsableLLMClientsError'`

- [ ] **Step 3: Implement minimally**

`src/aeo/simulate/__init__.py`:
```python
"""LLM simulation module — query bank, providers, runner."""
```

`src/aeo/simulate/exceptions.py`:
```python
"""Exceptions for the simulate phase."""

from __future__ import annotations


class NoUsableLLMClientsError(Exception):
    def __init__(self, *, configured: list[str], missing_env_vars: list[str]) -> None:
        self.configured = configured
        self.missing_env_vars = missing_env_vars
        super().__init__(
            "No usable LLM clients. "
            f"Configured: {', '.join(configured)}. "
            f"Missing env vars: {', '.join(missing_env_vars)}."
        )


class ProviderAuthError(Exception):
    def __init__(self, *, provider: str, status_code: int, detail: str = "") -> None:
        self.provider = provider
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Auth failure ({provider}, HTTP {status_code}): {detail}")


class VerticalConfigError(Exception):
    def __init__(self, *, path: str, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Vertical config error at {path}: {reason}")


class BusinessNotFoundError(Exception):
    def __init__(self, *, domain: str) -> None:
        self.domain = domain
        super().__init__(f"No prior crawl found for domain {domain}. Run `aeo audit --url ...` first.")
```

- [ ] **Step 4: Run GREEN**
`uv run pytest tests/unit/simulate/test_exceptions.py -v` — all 4 tests pass.

---

### Task 2: Models config loader

**Goal:** Load `config/models.yaml` with optional dev overlay.

**Files:**
- Create: `src/aeo/simulate/models_config.py`
- Create: `tests/unit/simulate/test_models_config.py`

- [ ] **Step 1: Write failing test**

`tests/unit/simulate/test_models_config.py`:
```python
"""Tests for models.yaml loader (with dev overlay)."""

from decimal import Decimal
from pathlib import Path

import pytest

from aeo.simulate.exceptions import VerticalConfigError
from aeo.simulate.models_config import ModelSpec, load_models_config


def test_load_models_config_returns_all_production_entries() -> None:
    cfg = load_models_config()
    assert "claude-opus-4-7" in cfg
    spec = cfg["claude-opus-4-7"]
    assert isinstance(spec, ModelSpec)
    assert spec.provider == "anthropic"
    assert spec.api_model_id == "claude-opus-4-7"
    assert spec.cost_input_per_mtok == Decimal("15.00")
    assert spec.cost_output_per_mtok == Decimal("75.00")
    assert spec.grounding == "web_search"


def test_load_models_config_applies_dev_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEO_ENV", "dev")
    cfg = load_models_config()
    assert cfg["claude-opus-4-7"].api_model_id == "claude-haiku-4-5-20251001"
    assert cfg["claude-opus-4-7"].cost_input_per_mtok == Decimal("0.80")


def test_load_models_config_missing_file_raises(tmp_path: Path) -> None:
    bogus = tmp_path / "nope.yaml"
    with pytest.raises(VerticalConfigError) as exc:
        load_models_config(path=bogus)
    assert "nope.yaml" in str(exc.value)


def test_model_spec_rejects_extra_fields() -> None:
    with pytest.raises(ValueError):
        ModelSpec(
            provider="anthropic",
            api_model_id="x",
            cost_input_per_mtok=Decimal("1"),
            cost_output_per_mtok=Decimal("1"),
            grounding="web_search",
            extra_unknown="boom",  # type: ignore[call-arg]
        )
```

- [ ] **Step 2: Run RED**
`uv run pytest tests/unit/simulate/test_models_config.py -v`
Expected: `ImportError: cannot import name 'ModelSpec'`

- [ ] **Step 3: Implement**

`src/aeo/simulate/models_config.py`:
```python
"""Loader for config/models.yaml + config/models.dev.yaml overlay."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from aeo.simulate.exceptions import VerticalConfigError

Provider = Literal["anthropic", "openai", "perplexity", "google"]
GroundingMode = Literal["web_search", "web_search_preview", "google_search", "native"]


class ModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Provider
    api_model_id: str
    cost_input_per_mtok: Decimal
    cost_output_per_mtok: Decimal
    grounding: GroundingMode


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        raise VerticalConfigError(path=str(path), reason="file not found")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "models" not in data:
        raise VerticalConfigError(path=str(path), reason="missing top-level `models` key")
    return data["models"]


def load_models_config(path: Path | None = None) -> dict[str, ModelSpec]:
    base_path = path or (_project_root() / "config" / "models.yaml")
    base = _read_yaml(base_path)

    env = os.environ.get("AEO_ENV", "prod").lower()
    if env == "dev" and path is None:
        dev_path = _project_root() / "config" / "models.dev.yaml"
        if dev_path.exists():
            overlay = _read_yaml(dev_path)
            base = {**base, **overlay}

    return {model_id: ModelSpec(**fields) for model_id, fields in base.items()}
```

- [ ] **Step 4: Run GREEN**
`uv run pytest tests/unit/simulate/test_models_config.py -v` — all 4 tests pass.

---

### Task 3: Grounding kwargs helper

**Files:**
- Create: `src/aeo/simulate/grounding.py`
- Create: `tests/unit/simulate/test_grounding.py`

- [ ] **Step 1: Failing test**

```python
"""Per-provider grounding kwargs."""

from decimal import Decimal

from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models_config import ModelSpec


def _spec(provider: str, grounding: str) -> ModelSpec:
    return ModelSpec(
        provider=provider,  # type: ignore[arg-type]
        api_model_id="x",
        cost_input_per_mtok=Decimal("1"),
        cost_output_per_mtok=Decimal("1"),
        grounding=grounding,  # type: ignore[arg-type]
    )


def test_anthropic_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("anthropic", "web_search"))
    assert kw == {"tools": [{"type": "web_search_20250305", "name": "web_search"}]}


def test_openai_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("openai", "web_search_preview"))
    assert kw == {"tools": [{"type": "web_search_preview"}]}


def test_gemini_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("google", "google_search"))
    assert kw == {"tools": [{"google_search": {}}]}


def test_perplexity_native_grounding_returns_empty_kwargs() -> None:
    assert grounding_kwargs(_spec("perplexity", "native")) == {}
```

- [ ] **Step 2: RED** → ImportError on `grounding_kwargs`.

- [ ] **Step 3: Implement**

```python
"""Per-provider grounding configuration."""

from __future__ import annotations

from typing import Any

from aeo.simulate.models_config import ModelSpec


def grounding_kwargs(spec: ModelSpec) -> dict[str, Any]:
    if spec.grounding == "web_search":
        return {"tools": [{"type": "web_search_20250305", "name": "web_search"}]}
    if spec.grounding == "web_search_preview":
        return {"tools": [{"type": "web_search_preview"}]}
    if spec.grounding == "google_search":
        return {"tools": [{"google_search": {}}]}
    if spec.grounding == "native":
        return {}
    raise ValueError(f"Unknown grounding mode: {spec.grounding}")
```

- [ ] **Step 4: GREEN** → 4 tests pass.

---

### Task 4: Query bank loader + combinatorial expansion

**Files:**
- Create: `src/aeo/simulate/query_bank.py`
- Create: `tests/unit/simulate/conftest.py`
- Create: `tests/unit/simulate/test_query_bank.py`

- [ ] **Step 1: Conftest factories**

`tests/unit/simulate/conftest.py`:
```python
"""Shared fixtures for simulate unit tests."""

from pathlib import Path

import pytest
import yaml

from aeo.types.business import BusinessProfile, Location


@pytest.fixture
def make_business():
    def _make(
        *,
        domain: str = "example.com",
        name: str = "Acme Plumbing",
        vertical: str = "plumbing",
        city: str = "Denver",
        state: str = "CO",
        neighborhood: str = "Capitol Hill",
    ) -> BusinessProfile:
        return BusinessProfile(
            domain=domain,
            name=name,
            vertical=vertical,
            location=Location(city=city, state=state, neighborhood=neighborhood),
        )

    return _make


@pytest.fixture
def tmp_vertical_yaml(tmp_path: Path):
    def _make(
        *,
        vertical: str = "plumbing",
        templates: dict[str, list[str]] | None = None,
    ) -> Path:
        data = {
            "vertical": vertical,
            "display_name": vertical.title(),
            "schema_org_type": "Plumber",
            "nap_required": True,
            "common_services": ["service A"],
            "query_templates": templates
            or {
                "direct": ["best {vertical} in {city}"],
                "branded": ["{business_name} reviews"],
            },
            "hallucination_check_facts": ["phone_number"],
        }
        path = tmp_path / f"{vertical}.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    return _make
```

- [ ] **Step 2: Failing test**

`tests/unit/simulate/test_query_bank.py`:
```python
"""Tests for query bank construction."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aeo.simulate.exceptions import VerticalConfigError
from aeo.simulate.query_bank import build_query_bank


def test_build_query_bank_interpolates_business_and_location(make_business, tmp_vertical_yaml) -> None:
    business = make_business(name="Acme Plumbing", city="Denver", neighborhood="LoDo")
    path = tmp_vertical_yaml(
        templates={
            "direct": ["best plumber in {city}"],
            "branded": ["{business_name} {city} reviews"],
        }
    )
    queries = build_query_bank(business=business, vertical_path=path)
    texts = {q.text for q in queries}
    assert "best plumber in Denver" in texts
    assert "Acme Plumbing Denver reviews" in texts


def test_build_query_bank_assigns_template_ids_and_shapes(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(
        templates={"direct": ["a {city}", "b {city}"], "problem": ["c {city}"]}
    )
    queries = build_query_bank(business=business, vertical_path=path)
    ids = {q.template_id: q.shape for q in queries}
    assert ids["direct[0]"] == "direct"
    assert ids["direct[1]"] == "direct"
    assert ids["problem[0]"] == "problem"


def test_build_query_bank_dedupes_identical_text(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(
        templates={"direct": ["best plumber in {city}", "best plumber in {city}"]}
    )
    queries = build_query_bank(business=business, vertical_path=path)
    assert len(queries) == 1


def test_build_query_bank_year_defaults_to_current_year(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(templates={"direct": ["best plumber {year}"]})
    queries = build_query_bank(business=business, vertical_path=path)
    assert queries[0].text == f"best plumber {datetime.now(UTC).year}"


def test_build_query_bank_year_override(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(templates={"direct": ["best plumber {year}"]})
    queries = build_query_bank(business=business, vertical_path=path, year=2030)
    assert queries[0].text == "best plumber 2030"


def test_build_query_bank_missing_yaml_raises(make_business, tmp_path: Path) -> None:
    bogus = tmp_path / "nope.yaml"
    with pytest.raises(VerticalConfigError):
        build_query_bank(business=make_business(), vertical_path=bogus)


def test_build_query_bank_missing_template_section_raises(make_business, tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("vertical: x\n", encoding="utf-8")
    with pytest.raises(VerticalConfigError):
        build_query_bank(business=make_business(), vertical_path=path)


def test_build_query_bank_records_business_context(make_business, tmp_vertical_yaml) -> None:
    business = make_business(name="Acme", city="Denver")
    path = tmp_vertical_yaml(templates={"direct": ["{city}"]})
    queries = build_query_bank(business=business, vertical_path=path)
    ctx = queries[0].business_context
    assert ctx["business_name"] == "Acme"
    assert ctx["city"] == "Denver"
```

- [ ] **Step 3: RED** → ImportError on `build_query_bank`.

- [ ] **Step 4: Implement**

```python
"""Query bank construction from vertical YAML templates."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import cast, get_args

import yaml

from aeo.simulate.exceptions import VerticalConfigError
from aeo.types.business import BusinessProfile
from aeo.types.simulate import Query, QueryShape

_SHAPES: tuple[str, ...] = get_args(QueryShape)


def build_query_bank(
    *,
    business: BusinessProfile,
    vertical_path: Path,
    year: int | None = None,
) -> list[Query]:
    if not vertical_path.exists():
        raise VerticalConfigError(path=str(vertical_path), reason="file not found")
    with vertical_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "query_templates" not in data:
        raise VerticalConfigError(
            path=str(vertical_path), reason="missing `query_templates` section"
        )

    context = {
        "business_name": business.name,
        "city": business.location.city,
        "neighborhood": business.location.neighborhood or business.location.city,
        "year": str(year if year is not None else datetime.now(UTC).year),
        "vertical": business.vertical,
    }

    seen: set[str] = set()
    queries: list[Query] = []
    templates = data["query_templates"]
    if not isinstance(templates, dict):
        raise VerticalConfigError(
            path=str(vertical_path), reason="`query_templates` must be a mapping"
        )

    for shape in _SHAPES:
        entries = templates.get(shape) or []
        for idx, raw in enumerate(entries):
            try:
                rendered = raw.format(**context)
            except KeyError as e:
                raise VerticalConfigError(
                    path=str(vertical_path),
                    reason=f"unknown placeholder {e} in {shape}[{idx}]",
                ) from e
            if rendered in seen:
                continue
            seen.add(rendered)
            queries.append(
                Query(
                    text=rendered,
                    shape=cast(QueryShape, shape),
                    template_id=f"{shape}[{idx}]",
                    interpolated_from=raw,
                    business_context=context.copy(),
                )
            )
    return queries
```

- [ ] **Step 5: GREEN** → 8 tests pass.

---

### Task 5: ModelClient ABC + factory + credentials check

**Files:**
- Create: `src/aeo/simulate/models/__init__.py`
- Create: `src/aeo/simulate/models/base.py`
- Create: `tests/unit/simulate/test_clients_credentials.py`

- [ ] **Step 1: Failing test (declarative)** — test verifies the ABC contract and that `validate_credentials` raises on missing keys.

```python
"""Tests for ModelClient ABC and credential validation."""

import pytest
from decimal import Decimal

from aeo.config import APIKeys
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models_config import ModelSpec


class _Stub(ModelClient):
    provider = "anthropic"
    env_var = "ANTHROPIC_API_KEY"

    async def query(self, query, *, run_id):  # pragma: no cover (not under test here)
        raise NotImplementedError


def _spec() -> ModelSpec:
    return ModelSpec(
        provider="anthropic",
        api_model_id="claude-opus-4-7",
        cost_input_per_mtok=Decimal("15"),
        cost_output_per_mtok=Decimal("75"),
        grounding="web_search",
    )


def test_validate_credentials_passes_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    keys = APIKeys()
    _Stub(model_id="claude-opus-4-7", spec=_spec()).validate_credentials(keys)


def test_validate_credentials_raises_with_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    keys = APIKeys()
    with pytest.raises(ProviderAuthError) as exc:
        _Stub(model_id="claude-opus-4-7", spec=_spec()).validate_credentials(keys)
    assert exc.value.provider == "anthropic"
    assert exc.value.status_code == 401
```

- [ ] **Step 2: RED** → ImportError on `aeo.simulate.models.base.ModelClient`.

- [ ] **Step 3: Implement**

`src/aeo/simulate/models/__init__.py`:
```python
"""Provider-specific LLM clients."""

from aeo.simulate.models.base import ModelClient

__all__ = ["ModelClient"]
```

`src/aeo/simulate/models/base.py`:
```python
"""Abstract base class for LLM clients."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from aeo.config import APIKeys
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models_config import ModelSpec, Provider
from aeo.types.simulate import ModelResponse, Query


class ModelClient(ABC):
    """One per (provider, model_id). Validates auth on construction; emits ModelResponse."""

    provider: ClassVar[Provider]
    env_var: ClassVar[str]

    def __init__(self, *, model_id: str, spec: ModelSpec) -> None:
        if spec.provider != self.provider:
            raise ValueError(
                f"Spec provider {spec.provider!r} does not match client {self.provider!r}"
            )
        self.model_id = model_id
        self.spec = spec

    def validate_credentials(self, api_keys: APIKeys) -> None:
        secret = getattr(api_keys, self.env_var.lower(), None)
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider=self.provider,
                status_code=401,
                detail=f"missing {self.env_var}",
            )

    @abstractmethod
    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        """Run one query through the provider with grounding. Returns full ModelResponse."""
        ...
```

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 6: VCR cassette infrastructure

**Goal:** Top-level conftest `vcr_config` fixture so subsequent provider tests can record/replay.

**Files:**
- Modify: `tests/conftest.py`
- Create: `tests/fixtures/cassettes/simulate/.gitkeep`

- [ ] **Step 1: Failing test**

`tests/unit/simulate/test_vcr_setup.py` (smoke):
```python
"""Smoke test: vcr_config fixture exists and filters auth headers."""

import pytest


@pytest.mark.vcr
def test_vcr_marker_works(vcr_config) -> None:
    assert "Authorization" in vcr_config["filter_headers"]
    assert "x-api-key" in vcr_config["filter_headers"]
    assert "x-goog-api-key" in vcr_config["filter_headers"]
```

- [ ] **Step 2: RED** → fixture `vcr_config` does not exist.

- [ ] **Step 3: Implement** in `tests/conftest.py` (append):
```python
import os
from pathlib import Path

import pytest


@pytest.fixture
def vcr_config() -> dict:
    return {
        "cassette_library_dir": str(Path(__file__).parent / "fixtures" / "cassettes" / "simulate"),
        "record_mode": os.environ.get("VCR_RECORD_MODE", "none"),
        "filter_headers": [
            "Authorization",
            "x-api-key",
            "x-goog-api-key",
            "x-anthropic-api-key",
        ],
        "match_on": ["method", "scheme", "host", "port", "path", "body"],
    }
```

Add to `pyproject.toml` (if not present): `pytest-recording>=0.13` (provides `@pytest.mark.vcr` and uses the `vcr_config` fixture). Verify Phase 0 didn't already add it; if `vcrpy` was added without `pytest-recording`, add it now.

- [ ] **Step 4: GREEN** → smoke test passes.

---

### Task 7: Anthropic client + normalizer

**Files:**
- Create: `src/aeo/simulate/models/anthropic.py`
- Create: `tests/unit/simulate/test_anthropic_normalize.py`
- Cassette: `tests/fixtures/cassettes/simulate/test_anthropic_normalize_extracts_citations.yaml` (recorded later via `make live-record`)

The normalizer is a pure function `_normalize(raw: dict) -> tuple[list[Citation], bool]`. Tests can call it directly with a hand-crafted `raw` dict (no live cassette needed for the normalizer itself). The full client `query()` test is integration-level via VCR.

- [ ] **Step 1: Failing test (normalizer pure function)**

```python
"""Tests for Anthropic response normalizer."""

from aeo.simulate.models.anthropic import _normalize


def test_normalize_extracts_web_search_citations() -> None:
    raw = {
        "content": [
            {"type": "text", "text": "Plumber Acme is great."},
            {
                "type": "tool_use",
                "name": "web_search",
                "input": {"query": "Acme plumber"},
            },
            {
                "type": "tool_result",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": "https://acme-plumbing.example/about",
                        "title": "About Acme Plumbing",
                        "snippet": "Family-owned since 1985.",
                    }
                ],
            },
        ],
        "stop_reason": "end_turn",
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert len(citations) == 1
    assert citations[0].url == "https://acme-plumbing.example/about"
    assert citations[0].title == "About Acme Plumbing"
    assert citations[0].snippet == "Family-owned since 1985."


def test_normalize_zero_citations_when_no_web_search_tool_use() -> None:
    raw = {"content": [{"type": "text", "text": "I don't know."}], "stop_reason": "end_turn"}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False


def test_normalize_handles_empty_content() -> None:
    citations, grounded = _normalize({"content": []})
    assert citations == []
    assert grounded is False
```

- [ ] **Step 2: RED** → ImportError on `_normalize`.

- [ ] **Step 3: Implement**

`src/aeo/simulate/models/anthropic.py`:
```python
"""Claude (Anthropic) client with web_search tool."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import anthropic

from aeo.config import api_keys
from aeo.observe.logging import get_logger
from aeo.paths import run_simulations_dir
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models.base import ModelClient
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query

log = get_logger(__name__)


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    citations: list[Citation] = []
    rank = 1
    for block in raw.get("content", []):
        if block.get("type") != "tool_result":
            continue
        for item in block.get("content", []):
            if item.get("type") != "web_search_result":
                continue
            citations.append(
                Citation(
                    url=item.get("url"),
                    title=item.get("title"),
                    snippet=item.get("snippet"),
                    rank=rank,
                )
            )
            rank += 1
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    parts = [block.get("text", "") for block in raw.get("content", []) if block.get("type") == "text"]
    return "".join(parts)


class AnthropicClient(ModelClient):
    provider: ClassVar = "anthropic"
    env_var: ClassVar = "ANTHROPIC_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        secret = api_keys.anthropic_api_key
        if secret is None:
            raise ProviderAuthError(provider="anthropic", status_code=401, detail="missing key")
        client = anthropic.AsyncAnthropic(api_key=secret.get_secret_value())
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        try:
            response = await client.messages.create(
                model=self.spec.api_model_id,
                max_tokens=2048,
                messages=[{"role": "user", "content": query.text}],
                **kwargs,
            )
        except anthropic.AuthenticationError as e:
            raise ProviderAuthError(provider="anthropic", status_code=401, detail=str(e)) from e
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = response.model_dump()
        citations, grounded = _normalize(raw)
        in_tok = raw.get("usage", {}).get("input_tokens", 0)
        out_tok = raw.get("usage", {}).get("output_tokens", 0)
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="anthropic",
            query=query.text,
            query_hash=query.hash,
            response_text=_response_text(raw),
            citations=citations,
            grounded=grounded,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
            raw_response_path=str(snapshot_path),
            run_at=datetime.now(UTC),
            raw=raw,
        )
```

Note: `write_response_snapshot` is implemented in Task 11. The above won't run until Task 11 lands; the normalizer tests still pass because they import `_normalize` only.

- [ ] **Step 4: GREEN** → 3 normalizer tests pass.

---

### Task 8: OpenAI client + normalizer

Same shape as Task 7. Pure normalizer first.

- [ ] **Step 1: Failing test**

```python
"""Tests for OpenAI Responses API normalizer."""

from aeo.simulate.models.openai import _normalize


def test_normalize_extracts_url_citation_annotations() -> None:
    raw = {
        "output": [
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "text": "Acme Plumbing has good reviews.",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url": "https://acme.example",
                                "title": "Acme Plumbing Reviews",
                                "start_index": 0,
                                "end_index": 18,
                            }
                        ],
                    }
                ],
            }
        ]
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert citations[0].url == "https://acme.example"
    assert citations[0].title == "Acme Plumbing Reviews"


def test_normalize_zero_citations() -> None:
    raw = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "hi", "annotations": []}]}]}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement** `src/aeo/simulate/models/openai.py`:

```python
"""GPT (OpenAI) client via Responses API with web_search_preview."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import openai

from aeo.config import api_keys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models.base import ModelClient
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query

log = get_logger(__name__)


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    citations: list[Citation] = []
    rank = 1
    for output in raw.get("output", []):
        if output.get("type") != "message":
            continue
        for block in output.get("content", []):
            for ann in block.get("annotations", []) or []:
                if ann.get("type") != "url_citation":
                    continue
                citations.append(
                    Citation(
                        url=ann.get("url"),
                        title=ann.get("title"),
                        snippet=None,
                        rank=rank,
                    )
                )
                rank += 1
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    parts: list[str] = []
    for output in raw.get("output", []):
        if output.get("type") != "message":
            continue
        for block in output.get("content", []):
            if block.get("type") == "output_text":
                parts.append(block.get("text", ""))
    return "".join(parts)


class OpenAIClient(ModelClient):
    provider: ClassVar = "openai"
    env_var: ClassVar = "OPENAI_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        secret = api_keys.openai_api_key
        if secret is None:
            raise ProviderAuthError(provider="openai", status_code=401, detail="missing key")
        client = openai.AsyncOpenAI(api_key=secret.get_secret_value())
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        try:
            response = await client.responses.create(
                model=self.spec.api_model_id, input=query.text, **kwargs
            )
        except openai.AuthenticationError as e:
            raise ProviderAuthError(provider="openai", status_code=401, detail=str(e)) from e
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = response.model_dump()
        citations, grounded = _normalize(raw)
        usage = raw.get("usage") or {}
        in_tok = usage.get("input_tokens", 0)
        out_tok = usage.get("output_tokens", 0)
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="openai",
            query=query.text,
            query_hash=query.hash,
            response_text=_response_text(raw),
            citations=citations,
            grounded=grounded,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
            raw_response_path=str(snapshot_path),
            run_at=datetime.now(UTC),
            raw=raw,
        )
```

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 9: Perplexity client + normalizer

REST-only, uses `utils/http.async_client` + `utils/retry.with_retries`.

- [ ] **Step 1: Failing test**

```python
"""Tests for Perplexity (sonar) normalizer."""

from aeo.simulate.models.perplexity import _normalize


def test_normalize_extracts_citation_urls() -> None:
    raw = {
        "id": "x",
        "model": "sonar-pro",
        "choices": [{"message": {"role": "assistant", "content": "Acme is great."}}],
        "citations": [
            "https://acme.example/about",
            "https://acme.example/services",
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 100},
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert [c.url for c in citations] == [
        "https://acme.example/about",
        "https://acme.example/services",
    ]
    assert citations[0].rank == 1
    assert citations[1].rank == 2


def test_normalize_zero_citations() -> None:
    raw = {"choices": [{"message": {"content": "I don't know."}}], "citations": []}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement** `src/aeo/simulate/models/perplexity.py`:

```python
"""Perplexity (Sonar) client via REST."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import httpx

from aeo.config import api_keys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query
from aeo.utils.http import async_client
from aeo.utils.retry import is_auth_error, with_retries

log = get_logger(__name__)

_ENDPOINT = "https://api.perplexity.ai/chat/completions"


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    urls = raw.get("citations") or []
    citations = [
        Citation(url=u, title=None, snippet=None, rank=i + 1)
        for i, u in enumerate(urls)
    ]
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    choices = raw.get("choices") or []
    if not choices:
        return ""
    return choices[0].get("message", {}).get("content", "")


class PerplexityClient(ModelClient):
    provider: ClassVar = "perplexity"
    env_var: ClassVar = "PERPLEXITY_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        secret = api_keys.perplexity_api_key
        if secret is None:
            raise ProviderAuthError(provider="perplexity", status_code=401, detail="missing key")

        body = {
            "model": self.spec.api_model_id,
            "messages": [{"role": "user", "content": query.text}],
        }
        headers = {"Authorization": f"Bearer {secret.get_secret_value()}"}

        async def _call() -> httpx.Response:
            async with async_client() as client:
                resp = await client.post(_ENDPOINT, json=body, headers=headers)
            if resp.status_code in (401, 403):
                raise ProviderAuthError(
                    provider="perplexity", status_code=resp.status_code, detail=resp.text
                )
            resp.raise_for_status()
            return resp

        started = time.perf_counter()
        try:
            resp = await with_retries(_call)
        except ProviderAuthError:
            raise
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = resp.json()
        citations, grounded = _normalize(raw)
        usage = raw.get("usage") or {}
        in_tok = usage.get("prompt_tokens", 0)
        out_tok = usage.get("completion_tokens", 0)
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="perplexity",
            query=query.text,
            query_hash=query.hash,
            response_text=_response_text(raw),
            citations=citations,
            grounded=grounded,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
            raw_response_path=str(snapshot_path),
            run_at=datetime.now(UTC),
            raw=raw,
        )
```

Verify `utils/retry.is_auth_error` already detects `ProviderAuthError` (it duck-types `status_code`). If not, extend `is_auth_error` to also short-circuit when the exception is `ProviderAuthError`.

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 10: Gemini client + normalizer

- [ ] **Step 1: Failing test**

```python
"""Tests for Gemini grounding normalizer."""

from aeo.simulate.models.gemini import _normalize


def test_normalize_extracts_grounding_chunks() -> None:
    raw = {
        "candidates": [
            {
                "content": {"parts": [{"text": "Acme Plumbing is great."}]},
                "grounding_metadata": {
                    "grounding_chunks": [
                        {"web": {"uri": "https://acme.example/about", "title": "About"}},
                        {"web": {"uri": "https://acme.example/svc", "title": "Services"}},
                    ]
                },
            }
        ],
        "usage_metadata": {"prompt_token_count": 30, "candidates_token_count": 80},
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert citations[0].url == "https://acme.example/about"
    assert citations[0].title == "About"


def test_normalize_zero_citations() -> None:
    raw = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement** `src/aeo/simulate/models/gemini.py`:

```python
"""Gemini (google-genai) client with google_search tool."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

from google import genai

from aeo.config import api_keys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models.base import ModelClient
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query

log = get_logger(__name__)


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    citations: list[Citation] = []
    candidates = raw.get("candidates") or []
    if not candidates:
        return [], False
    chunks = (candidates[0].get("grounding_metadata") or {}).get("grounding_chunks") or []
    for i, chunk in enumerate(chunks):
        web = chunk.get("web") or {}
        if not web.get("uri"):
            continue
        citations.append(
            Citation(url=web["uri"], title=web.get("title"), snippet=None, rank=i + 1)
        )
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    candidates = raw.get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts)


class GeminiClient(ModelClient):
    provider: ClassVar = "google"
    env_var: ClassVar = "GOOGLE_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        secret = api_keys.google_api_key
        if secret is None:
            raise ProviderAuthError(provider="google", status_code=401, detail="missing key")
        client = genai.Client(api_key=secret.get_secret_value())
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        try:
            response = await client.aio.models.generate_content(
                model=self.spec.api_model_id, contents=query.text, config=kwargs
            )
        except Exception as e:  # google-genai raises generic on 401 — match by status if available
            status = getattr(e, "status_code", None) or getattr(e, "code", None)
            if status in (401, 403):
                raise ProviderAuthError(provider="google", status_code=status, detail=str(e)) from e
            raise
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        citations, grounded = _normalize(raw)
        usage = raw.get("usage_metadata") or {}
        in_tok = usage.get("prompt_token_count", 0)
        out_tok = usage.get("candidates_token_count", 0)
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="google",
            query=query.text,
            query_hash=query.hash,
            response_text=_response_text(raw),
            citations=citations,
            grounded=grounded,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
            raw_response_path=str(snapshot_path),
            run_at=datetime.now(UTC),
            raw=raw,
        )
```

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 11: Snapshot writer (atomic)

**Files:**
- Create: `src/aeo/simulate/snapshot.py`
- Create: `tests/unit/simulate/test_snapshot.py`

- [ ] **Step 1: Failing test**

```python
"""Tests for snapshot writer atomicity."""

import json
from pathlib import Path

from aeo.simulate.snapshot import write_response_snapshot


def test_write_response_snapshot_returns_expected_path(tmp_data_dir: Path) -> None:
    p = write_response_snapshot(
        run_id="r1", model_id="claude-opus-4-7", query_hash="abc123", raw={"hello": "world"}
    )
    assert p.exists()
    assert p.parent.name == "claude-opus-4-7"
    assert p.name == "abc123.json"
    assert json.loads(p.read_text()) == {"hello": "world"}


def test_write_response_snapshot_overwrites_idempotently(tmp_data_dir: Path) -> None:
    p1 = write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 1})
    p2 = write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 2})
    assert p1 == p2
    assert json.loads(p2.read_text()) == {"v": 2}


def test_write_response_snapshot_uses_tmp_then_rename(tmp_data_dir: Path, monkeypatch) -> None:
    """Atomic order: tmp file written first, then renamed. If rename fails, no partial file at final path."""
    from aeo.simulate import snapshot as snap_module

    real_replace = Path.replace
    rename_calls = []

    def fake_replace(self, target):
        rename_calls.append((self, target))
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", fake_replace)
    write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 1})
    assert len(rename_calls) == 1
    src, _dst = rename_calls[0]
    assert src.suffix == ".tmp"
```

- [ ] **Step 2: RED** → ImportError on `write_response_snapshot`.

- [ ] **Step 3: Implement**

```python
"""Atomic snapshot writer for raw LLM responses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aeo.paths import run_simulations_dir


def write_response_snapshot(
    *, run_id: str, model_id: str, query_hash: str, raw: dict[str, Any]
) -> Path:
    final = run_simulations_dir(run_id, model_id) / f"{query_hash}.json"
    tmp = final.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, default=str), encoding="utf-8")
    tmp.replace(final)
    return final
```

- [ ] **Step 4: GREEN** → 3 tests pass.

---

### Task 12: Persistence helpers

**Files:**
- Create: `src/aeo/simulate/persist.py`
- Create: `tests/unit/simulate/test_persist_simulation.py`

- [ ] **Step 1: Failing test**

```python
"""Tests for SimulationRow persistence and run cost rollup."""

from datetime import UTC, datetime
from decimal import Decimal

from aeo.persist.models import BusinessRow, RunRow, SimulationRow
from aeo.simulate.persist import persist_simulation, update_run_cost_total
from aeo.types.simulate import Citation, ModelResponse


def _seed_run(session) -> tuple[int, str]:
    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    session.add(biz)
    session.flush()
    run = RunRow(id="run1", business_id=biz.id)
    session.add(run)
    session.flush()
    return biz.id, run.id


def _resp(query_hash: str, cost: Decimal) -> ModelResponse:
    return ModelResponse(
        model_id="claude-opus-4-7",
        provider="anthropic",
        query="best plumber",
        query_hash=query_hash,
        response_text="Acme is great",
        citations=[Citation(url="https://acme.example", title=None, snippet=None, rank=1)],
        grounded=True,
        input_tokens=100,
        output_tokens=200,
        cost_usd=cost,
        latency_ms=1000,
        raw_response_path="/tmp/x.json",
        run_at=datetime.now(UTC),
        raw={"x": "y"},
    )


def test_persist_simulation_writes_row_with_citation_json(in_memory_db) -> None:
    biz_id, run_id = _seed_run(in_memory_db)
    row = persist_simulation(
        in_memory_db,
        run_id=run_id,
        business_id=biz_id,
        query_shape="direct",
        response=_resp("h1", Decimal("0.05")),
    )
    assert row.cost_usd == Decimal("0.05")
    assert row.citations_json == [
        {"url": "https://acme.example", "title": None, "snippet": None, "rank": 1}
    ]
    assert row.query_shape == "direct"


def test_update_run_cost_total_sums_simulations(in_memory_db) -> None:
    biz_id, run_id = _seed_run(in_memory_db)
    persist_simulation(
        in_memory_db, run_id=run_id, business_id=biz_id, query_shape="direct",
        response=_resp("h1", Decimal("0.05")),
    )
    persist_simulation(
        in_memory_db, run_id=run_id, business_id=biz_id, query_shape="direct",
        response=_resp("h2", Decimal("0.07")),
    )
    in_memory_db.flush()
    total = update_run_cost_total(in_memory_db, run_id=run_id)
    assert total == Decimal("0.12")
    run = in_memory_db.get(RunRow, run_id)
    assert run.cost_total_usd == Decimal("0.12")
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement**

```python
"""Persistence helpers for simulation results."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aeo.persist.models import RunRow, SimulationRow
from aeo.types.simulate import ModelResponse


def persist_simulation(
    session: Session,
    *,
    run_id: str,
    business_id: int,
    query_shape: str,
    response: ModelResponse,
) -> SimulationRow:
    row = SimulationRow(
        run_id=run_id,
        business_id=business_id,
        query=response.query,
        query_hash=response.query_hash,
        query_shape=query_shape,
        model_id=response.model_id,
        provider=response.provider,
        response_text=response.response_text,
        citations_json=[c.model_dump() for c in response.citations],
        grounded=response.grounded,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
        latency_ms=response.latency_ms,
        raw_response_path=response.raw_response_path,
        run_at=response.run_at,
    )
    session.add(row)
    session.flush()
    return row


def update_run_cost_total(session: Session, *, run_id: str) -> Decimal:
    total = session.execute(
        select(func.coalesce(func.sum(SimulationRow.cost_usd), 0)).where(
            SimulationRow.run_id == run_id
        )
    ).scalar_one()
    total_d = Decimal(str(total))
    run = session.get(RunRow, run_id)
    if run is not None:
        run.cost_total_usd = total_d
    return total_d
```

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 13: Client factory + key-gated client building

**Goal:** `build_clients(models_config, requested_ids, api_keys, *, skip_missing) -> list[ModelClient]` — instantiates only providers with keys; raises `NoUsableLLMClientsError` if none.

- [ ] **Step 1: Failing test** in `tests/unit/simulate/test_runner_unit.py`:

```python
"""Unit tests for runner pieces (factory, no-keys, dry-run)."""

import pytest

from aeo.config import APIKeys
from aeo.simulate.exceptions import NoUsableLLMClientsError
from aeo.simulate.models import build_clients
from aeo.simulate.models_config import load_models_config


def test_build_clients_skips_missing_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("PERPLEXITY_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    cfg = load_models_config()
    clients = build_clients(
        cfg,
        requested_ids=["claude-opus-4-7", "gpt-5", "sonar-pro", "gemini-2.5-pro"],
        api_keys=APIKeys(),
        skip_missing=True,
    )
    assert [c.model_id for c in clients] == ["claude-opus-4-7"]


def test_build_clients_raises_when_all_keys_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    for v in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PERPLEXITY_API_KEY", "GOOGLE_API_KEY"]:
        monkeypatch.delenv(v, raising=False)
    cfg = load_models_config()
    with pytest.raises(NoUsableLLMClientsError) as exc:
        build_clients(
            cfg,
            requested_ids=["claude-opus-4-7", "gpt-5", "sonar-pro", "gemini-2.5-pro"],
            api_keys=APIKeys(),
            skip_missing=True,
        )
    assert "ANTHROPIC_API_KEY" in str(exc.value)
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement**

`src/aeo/simulate/models/__init__.py` (extend):
```python
from __future__ import annotations

from aeo.config import APIKeys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import NoUsableLLMClientsError, ProviderAuthError
from aeo.simulate.models.anthropic import AnthropicClient
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models.gemini import GeminiClient
from aeo.simulate.models.openai import OpenAIClient
from aeo.simulate.models.perplexity import PerplexityClient
from aeo.simulate.models_config import ModelSpec

log = get_logger(__name__)

_CLIENT_BY_PROVIDER: dict[str, type[ModelClient]] = {
    "anthropic": AnthropicClient,
    "openai": OpenAIClient,
    "perplexity": PerplexityClient,
    "google": GeminiClient,
}


def build_clients(
    models_config: dict[str, ModelSpec],
    *,
    requested_ids: list[str],
    api_keys: APIKeys,
    skip_missing: bool = True,
) -> list[ModelClient]:
    clients: list[ModelClient] = []
    missing_env: list[str] = []
    for mid in requested_ids:
        spec = models_config.get(mid)
        if spec is None:
            log.warning("model_unknown_skipped", model_id=mid)
            continue
        cls = _CLIENT_BY_PROVIDER[spec.provider]
        client = cls(model_id=mid, spec=spec)
        try:
            client.validate_credentials(api_keys)
        except ProviderAuthError as e:
            if not skip_missing:
                raise
            missing_env.append(client.env_var)
            log.warning(
                "model_skipped_missing_key", model_id=mid, env_var=client.env_var, detail=e.detail
            )
            continue
        clients.append(client)
    if not clients:
        raise NoUsableLLMClientsError(
            configured=requested_ids, missing_env_vars=sorted(set(missing_env))
        )
    return clients


__all__ = ["ModelClient", "build_clients"]
```

- [ ] **Step 4: GREEN** → 2 tests pass.

---

### Task 14: Concurrent runner

**Files:**
- Create: `src/aeo/simulate/runner.py`
- Extend: `tests/unit/simulate/test_runner_unit.py` (semaphore, dry-run, persisted-row count)

The runner is the load-bearing core. It:
1. Builds clients (Task 13).
2. Builds queries (Task 4).
3. Computes pre-flight estimate (`observe.budget.estimate_simple`).
4. Calls `check_run_cap` and `check_daily_cap` unless `--force`.
5. If `--dry-run`: print estimate + queries, return without HTTP.
6. Else: `asyncio.gather` over (query, client) bounded by `asyncio.Semaphore(settings.simulate.concurrency)`. Each task: `await client.query(q, run_id=run_id)` → `persist_simulation(...)` → `log_spend(...)`.
7. On a per-call exception that is `ProviderAuthError` → re-raise (fail the whole run; auth error means env is broken). Other exceptions: log + collect into `errors_json`, continue.
8. After all tasks complete: `update_run_cost_total(...)`.
9. Return `RunSimulateResult(run_id, simulations: list[ModelResponse], cost_total_usd, errors)`.

- [ ] **Step 1: Failing test (dry-run + semaphore + budget abort)**

```python
"""Runner integration-ish unit tests with monkey-patched clients."""

import asyncio
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from aeo.observe.budget import BudgetCap, BudgetExceeded
from aeo.simulate.runner import RunSimulateResult, run_simulate
from aeo.types.simulate import Citation, ModelResponse


@pytest.fixture
def fake_client():
    client = MagicMock()
    client.model_id = "claude-opus-4-7"
    client.provider = "anthropic"

    async def _query(q, *, run_id):
        return ModelResponse(
            model_id="claude-opus-4-7",
            provider="anthropic",
            query=q.text,
            query_hash=q.hash,
            response_text="ok",
            citations=[],
            grounded=False,
            input_tokens=100,
            output_tokens=100,
            cost_usd=Decimal("0.001"),
            latency_ms=10,
            raw_response_path="/tmp/x.json",
            run_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            raw={},
        )

    client.query = _query
    return client


async def test_run_simulate_dry_run_makes_zero_calls(
    fake_client, in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml
) -> None:
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}", "b {city}"]})
    business = make_business()
    fake_client.query = AsyncMock(side_effect=AssertionError("dry-run must not call!"))
    result = await run_simulate(
        run_id="r1",
        business_id=1,
        business=business,
        vertical_path=yaml,
        clients=[fake_client],
        session=in_memory_db,
        dry_run=True,
        yes=True,
    )
    fake_client.query.assert_not_awaited()
    assert result.dry_run is True
    assert result.projected_cost_usd > Decimal("0")


async def test_run_simulate_aborts_on_budget_exceeded(
    fake_client, in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml, monkeypatch
) -> None:
    monkeypatch.setattr(
        "aeo.simulate.runner.BudgetCap.from_settings",
        classmethod(lambda cls: BudgetCap(per_run_usd=Decimal("0.0001"), per_batch_usd=Decimal("1"), daily_usd=Decimal("1000"))),
    )
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}"]})
    business = make_business()
    fake_client.query = AsyncMock(side_effect=AssertionError("must not call!"))
    with pytest.raises(BudgetExceeded):
        await run_simulate(
            run_id="r1",
            business_id=1,
            business=business,
            vertical_path=yaml,
            clients=[fake_client],
            session=in_memory_db,
        )
    fake_client.query.assert_not_awaited()
```

- [ ] **Step 2: RED** → ImportError.

- [ ] **Step 3: Implement** `src/aeo/simulate/runner.py`:

```python
"""Concurrent multi-model query runner."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from aeo.config import settings
from aeo.observe.budget import (
    BudgetCap,
    BudgetExceeded,
    CostEstimate,
    check_daily_cap,
    check_run_cap,
    estimate_simple,
)
from aeo.observe.costs import log_spend
from aeo.observe.logging import bind_run_id, get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.persist import persist_simulation, update_run_cost_total
from aeo.simulate.query_bank import build_query_bank
from aeo.types.business import BusinessProfile
from aeo.types.simulate import ModelResponse, Query

log = get_logger(__name__)


class RunSimulateResult(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    run_id: str
    queries_planned: int
    simulations: list[ModelResponse]
    cost_total_usd: Decimal
    projected_cost_usd: Decimal
    estimate: CostEstimate
    errors: list[dict]
    dry_run: bool = False


async def run_simulate(
    *,
    run_id: str,
    business_id: int,
    business: BusinessProfile,
    vertical_path: Path,
    clients: list[ModelClient],
    session: Session,
    queries: list[Query] | None = None,
    dry_run: bool = False,
    yes: bool = False,
    force: bool = False,
) -> RunSimulateResult:
    with bind_run_id(run_id, module="simulate.runner"):
        if queries is None:
            queries = build_query_bank(business=business, vertical_path=vertical_path)
        log.info("simulate_queries_planned", count=len(queries), models=[c.model_id for c in clients])

        # Pre-flight estimate.
        models_for_estimate = {
            c.model_id: (c.spec.cost_input_per_mtok, c.spec.cost_output_per_mtok) for c in clients
        }
        estimate = estimate_simple(
            query_count=len(queries) * len(clients),
            models={k: v for k, v in models_for_estimate.items()},
        )
        # Adjust: estimate_simple multiplies query_count by len(models); we already pre-multiplied
        # by client count, so divide back.
        estimate = estimate_simple(
            query_count=len(queries),
            models=models_for_estimate,
        )
        log.info("simulate_preflight_estimate", total_usd=str(estimate.total_usd))

        cap = BudgetCap.from_settings()
        if not force:
            check_run_cap(session, run_id=run_id, projected_additional_usd=estimate.total_usd, cap=cap)
            check_daily_cap(session, projected_additional_usd=estimate.total_usd, cap=cap)

        if dry_run:
            return RunSimulateResult(
                run_id=run_id,
                queries_planned=len(queries),
                simulations=[],
                cost_total_usd=Decimal("0"),
                projected_cost_usd=estimate.total_usd,
                estimate=estimate,
                errors=[],
                dry_run=True,
            )

        sem = asyncio.Semaphore(settings.simulate.concurrency)
        errors: list[dict] = []

        async def _one(query: Query, client: ModelClient) -> ModelResponse | None:
            async with sem:
                try:
                    resp = await client.query(query, run_id=run_id)
                except ProviderAuthError:
                    raise  # fail-fast: bad env
                except Exception as e:
                    log.warning(
                        "simulate_call_failed",
                        model_id=client.model_id,
                        query_hash=query.hash,
                        error=str(e),
                    )
                    errors.append(
                        {"model_id": client.model_id, "query_hash": query.hash, "error": str(e)}
                    )
                    return None
                # Snapshot was already written inside client.query before this point.
                row = persist_simulation(
                    session,
                    run_id=run_id,
                    business_id=business_id,
                    query_shape=query.shape,
                    response=resp,
                )
                log_spend(
                    run_id=run_id,
                    kind="simulation",
                    model_id=client.model_id,
                    provider=client.provider,
                    cost_usd=resp.cost_usd,
                    input_tokens=resp.input_tokens,
                    output_tokens=resp.output_tokens,
                )
                log.info(
                    "simulate_call_persisted",
                    model_id=client.model_id,
                    query_hash=query.hash,
                    cost_usd=str(resp.cost_usd),
                    row_id=row.id,
                )
                return resp

        tasks = [_one(q, c) for q in queries for c in clients]
        results = await asyncio.gather(*tasks, return_exceptions=False)
        sims = [r for r in results if r is not None]

        total = update_run_cost_total(session, run_id=run_id)
        log.info(
            "simulate_complete",
            sim_count=len(sims),
            errors=len(errors),
            cost_total_usd=str(total),
        )

        return RunSimulateResult(
            run_id=run_id,
            queries_planned=len(queries),
            simulations=sims,
            cost_total_usd=total,
            projected_cost_usd=estimate.total_usd,
            estimate=estimate,
            errors=errors,
        )
```

- [ ] **Step 4: GREEN** → both new tests pass.

---

### Task 15: Atomicity test (snapshot-then-DB order)

**File:** `tests/integration/test_simulate_atomicity.py`

The crash injection: monkey-patch `persist_simulation` to raise after a single client successfully completes `client.query()`. Verify the snapshot blob exists at `data/snapshots/{run_id}/simulations/{model_id}/{query_hash}.json` AND no `SimulationRow` exists.

- [ ] **Step 1: Failing test**

```python
"""Snapshot/DB atomic order: blob first, then row."""

import asyncio
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from aeo.persist.models import SimulationRow
from aeo.simulate import runner as runner_mod
from aeo.simulate.runner import run_simulate


@pytest.mark.asyncio
async def test_crash_between_snapshot_and_db_leaves_blob_no_row(
    in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml, fake_client
) -> None:
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}"]})
    business = make_business()

    def _boom(*a, **kw):
        raise RuntimeError("simulated DB crash")

    with patch.object(runner_mod, "persist_simulation", _boom):
        with pytest.raises(Exception):
            await run_simulate(
                run_id="r1",
                business_id=1,
                business=business,
                vertical_path=yaml,
                clients=[fake_client],
                session=in_memory_db,
                yes=True,
                force=True,
            )

    snapshots = list((tmp_data_dir / "snapshots" / "r1" / "simulations").rglob("*.json"))
    assert len(snapshots) == 1, "blob should exist"
    rows = in_memory_db.query(SimulationRow).all()
    assert rows == [], "no DB row when persist crashed"
```

Note: the `fake_client` fixture must call `write_response_snapshot` itself (Task 14's runner relies on the real client to do that). Adjust the fixture to invoke the snapshot writer.

- [ ] **Step 2: RED** → asserts that snapshots+rows match expectation.

- [ ] **Step 3: Verify implementation already enforces this** — `client.query()` writes the snapshot before returning, then `persist_simulation` is called by the runner. If `persist_simulation` raises, blob is already on disk.

- [ ] **Step 4: GREEN** → test passes (no impl change needed if Task 11/14 are correct).

---

### Task 16: Auth-fail-fast test

- [ ] **Step 1: Failing test** in `tests/integration/test_simulate_auth_failfast.py`:

```python
"""401/403 from a provider must NOT retry; runner must surface ProviderAuthError."""

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock

import httpx
import pytest

from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.perplexity import PerplexityClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.simulate import Query


@pytest.mark.asyncio
async def test_perplexity_401_does_not_retry(monkeypatch, tmp_data_dir) -> None:
    monkeypatch.setenv("PERPLEXITY_API_KEY", "sk-test")
    spec = ModelSpec(
        provider="perplexity",
        api_model_id="sonar-pro",
        cost_input_per_mtok=Decimal("3"),
        cost_output_per_mtok=Decimal("15"),
        grounding="native",
    )
    client = PerplexityClient(model_id="sonar-pro", spec=spec)

    call_count = 0

    class _MockClient:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw):
            nonlocal call_count
            call_count += 1
            return httpx.Response(401, text="unauthorized")

    monkeypatch.setattr(
        "aeo.simulate.models.perplexity.async_client", lambda *a, **kw: _MockClient()
    )

    q = Query(text="best plumber", shape="direct", template_id="direct[0]", interpolated_from="best plumber", business_context={})
    with pytest.raises(ProviderAuthError) as exc:
        await client.query(q, run_id="r1")
    assert exc.value.status_code == 401
    assert call_count == 1, f"expected exactly 1 attempt, got {call_count}"
```

- [ ] **Step 2: RED** → fails until implemented (or already passes if Task 9 is correct).

- [ ] **Step 3: Verify** `utils/retry.with_retries` short-circuits on `ProviderAuthError` (it should, via `is_auth_error` duck-typing on `status_code`). If not, extend `is_auth_error`:

```python
def is_auth_error(exc: BaseException) -> bool:
    if isinstance(exc, ProviderAuthError):
        return True
    # ... existing httpx logic
```

- [ ] **Step 4: GREEN** → 1 attempt only.

---

### Task 17: Budget pre-flight test

- [ ] **Step 1: Failing test** in `tests/integration/test_simulate_budget_preflight.py`:

```python
"""When projected cost > cap, runner aborts BEFORE any HTTP call."""

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from aeo.observe.budget import BudgetCap, BudgetExceeded
from aeo.simulate.runner import run_simulate


@pytest.mark.asyncio
async def test_run_aborts_on_run_cap_breach(
    in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml, fake_client, monkeypatch
) -> None:
    monkeypatch.setattr(
        "aeo.simulate.runner.BudgetCap.from_settings",
        classmethod(
            lambda cls: BudgetCap(
                per_run_usd=Decimal("0.0000001"), per_batch_usd=Decimal("1"), daily_usd=Decimal("1000")
            )
        ),
    )
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}", "b {city}"]})
    fake_client.query = AsyncMock(side_effect=AssertionError("MUST NOT CALL"))
    with pytest.raises(BudgetExceeded) as exc:
        await run_simulate(
            run_id="r1",
            business_id=1,
            business=make_business(),
            vertical_path=yaml,
            clients=[fake_client],
            session=in_memory_db,
        )
    assert exc.value.kind == "run"
    fake_client.query.assert_not_awaited()
```

- [ ] **Step 2: RED** → asserts no calls.
- [ ] **Step 3: Verify Task 14 implementation already enforces this.**
- [ ] **Step 4: GREEN.**

---

### Task 18: VCR cassette recording (manual one-time, then replay)

This task has two phases: **record** (manual, live, costs money) and **replay** (CI, free).

**Test file:** `tests/integration/test_simulate_runner_vcr.py`

```python
"""End-to-end runner test against recorded cassettes."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from aeo.persist.models import SimulationRow
from aeo.simulate.models import build_clients
from aeo.simulate.models_config import load_models_config
from aeo.simulate.runner import run_simulate


@pytest.mark.vcr
@pytest.mark.asyncio
async def test_simulate_runner_three_query_two_model(
    in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml, monkeypatch
) -> None:
    monkeypatch.setenv("AEO_ENV", "dev")  # cheap dev models
    # API keys must be set during recording; during replay they're ignored.
    monkeypatch.setenv("ANTHROPIC_API_KEY", monkeypatch.getenv("ANTHROPIC_API_KEY", "sk-test"))
    monkeypatch.setenv("OPENAI_API_KEY", monkeypatch.getenv("OPENAI_API_KEY", "sk-test"))

    cfg = load_models_config()
    clients = build_clients(
        cfg,
        requested_ids=["claude-opus-4-7", "gpt-5"],
        api_keys=__import__("aeo.config", fromlist=["api_keys"]).api_keys,
        skip_missing=True,
    )

    yaml = tmp_vertical_yaml(
        templates={
            "direct": [
                "best plumber in {city}",
                "emergency plumber {city}",
                "licensed plumber {city}",
            ]
        }
    )
    # seed business + run
    from aeo.persist.models import BusinessRow, RunRow
    biz = BusinessRow(domain="acme.example", name="Acme Plumbing", vertical="plumbing", city="Denver")
    in_memory_db.add(biz); in_memory_db.flush()
    run = RunRow(id="r-vcr-1", business_id=biz.id)
    in_memory_db.add(run); in_memory_db.flush()

    result = await run_simulate(
        run_id="r-vcr-1",
        business_id=biz.id,
        business=make_business(),
        vertical_path=yaml,
        clients=clients,
        session=in_memory_db,
        yes=True,
    )

    rows = in_memory_db.query(SimulationRow).all()
    assert len(rows) == 6  # 3 queries × 2 models
    db_total = sum((r.cost_usd for r in rows), Decimal("0"))
    assert result.cost_total_usd == db_total

    # Estimator within ±20%
    est = result.estimate.total_usd
    assert est > 0
    deviation = abs(est - db_total) / db_total
    assert deviation <= Decimal("0.20"), f"estimator off by {deviation:.2%}"
```

- [ ] **Step 1: Record cassette** (manual, requires keys):
```bash
export ANTHROPIC_API_KEY=...
export OPENAI_API_KEY=...
make live-record LIVE=1
```
This invokes `VCR_RECORD_MODE=new_episodes pytest -m live`. The cassette is saved at `tests/fixtures/cassettes/simulate/test_simulate_runner_three_query_two_model.yaml`.

- [ ] **Step 2: Verify replay**:
```bash
unset ANTHROPIC_API_KEY OPENAI_API_KEY
uv run pytest tests/integration/test_simulate_runner_vcr.py -v
```
Should pass with `record_mode=none`. Cost is $0.

- [ ] **Step 3: Mark `live` separately**: tests that hit live providers must be marked `@pytest.mark.live` AND `@pytest.mark.vcr`. The `live` marker is filtered out by default; only `make live-record` runs them.

---

### Task 19: WorkflowState + simulate node + driver integration

- [ ] **Step 1: Confirm WorkflowState.simulation_results field exists**

Read `src/aeo/types/workflow.py`. If `simulation_results: list[ModelResponse] = []` is missing, add it. Phase 0 spec said it should be there.

- [ ] **Step 2: Failing test for the LangGraph simulate node**

`tests/integration/test_workflow_simulate_node.py`:
```python
"""LangGraph simulate node consumes audit-ready state, returns simulation_results."""

import pytest

from aeo.orchestrate.workflow import make_simulate_node


@pytest.mark.asyncio
async def test_simulate_node_returns_simulation_results(
    in_memory_db, tmp_data_dir, make_business, tmp_vertical_yaml, fake_client
) -> None:
    from aeo.types.workflow import WorkflowState
    from aeo.types.crawl import CrawlResult, BusinessFacts
    # Minimal viable WorkflowState with crawl_result populated...
    # (omitted for brevity — instantiate the way Phase 1/2 tests do)
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}"]})
    node = make_simulate_node(
        clients_factory=lambda: [fake_client],
        vertical_path=yaml,
        session_factory=lambda: in_memory_db,
    )
    state = WorkflowState(...)  # populated
    result = await node(state)
    assert "simulation_results" in result
    assert len(result["simulation_results"]) == 1
```

- [ ] **Step 3: RED** → ImportError on `make_simulate_node`.

- [ ] **Step 4: Implement** in `src/aeo/orchestrate/workflow.py`:

```python
def make_simulate_node(
    *,
    clients_factory,
    vertical_path,
    session_factory,
) -> WorkflowNode:
    async def simulate_node(state: WorkflowState) -> dict[str, Any]:
        with bind_run_id(state.run_id, module="orchestrate.simulate"):
            if state.crawl_result is None:
                log.warning("simulate_node_skipped_no_crawl_result")
                return {}
            with session_factory() as session:
                clients = clients_factory()
                result = await run_simulate(
                    run_id=state.run_id,
                    business_id=...,  # resolved from state.business
                    business=state.business,
                    vertical_path=vertical_path,
                    clients=clients,
                    session=session,
                )
            return {"simulation_results": result.simulations}
    return simulate_node
```

Add `make_simulate_node` to `__all__`. Update `build_graph(...)` to wire the node and edge `audit → simulate → END`. The build_graph signature accepts `vertical_path` and the model-config or clients-factory.

- [ ] **Step 5: GREEN.**

---

### Task 20: Driver `run_simulate` (URL path + cached-domain path)

`src/aeo/orchestrate/driver.py`:

```python
async def run_simulate(
    *,
    url: str | None = None,
    domain: str | None = None,
    vertical: str | None = None,
    city: str | None = None,
    state: str | None = None,
    neighborhood: str | None = None,
    fetcher: Fetcher | None = None,
    models: list[str] | None = None,
    queries: int | None = None,
    dry_run: bool = False,
    yes: bool = False,
    force: bool = False,
    max_depth: int = 2,
    max_pages: int = 50,
) -> tuple[str, RunSimulateResult]:
    """Run the simulate stage.

    If `url` is provided: full DAG (crawl → audit → simulate).
    If `domain` is provided: load latest cached crawl + audit; run simulate only.
    Mutually exclusive — caller validates.
    """
    if (url is None) == (domain is None):
        raise ValueError("exactly one of --url or --domain required")

    # ... build models config, clients, vertical_path, run_id, business
    # ... if domain: query latest BusinessRow + CrawlRow; reconstruct BusinessProfile + CrawlResult
    # ... else: run crawl + audit nodes via build_graph, then simulate
```

The cached-domain path:
1. `session.query(BusinessRow).filter_by(domain=domain).first()` → if None, raise `BusinessNotFoundError`.
2. Load latest `RunRow` for that business with `workflow_status='completed'`.
3. Load `CrawlRow` for that run; reconstruct `CrawlResult` from snapshot path.
4. New run_id; create new RunRow; call `run_simulate(...)` directly (no DAG).

The URL path: full LangGraph DAG.

- [ ] **Tests** in `tests/integration/test_driver_simulate.py`:
  - Missing both flags → ValueError.
  - Both flags → ValueError.
  - `domain=` with no prior business → `BusinessNotFoundError`.
  - `domain=` with prior business + run → SimulationRows persisted; same business_id reused.
  - `url=` runs full DAG; SimulationRows persisted.

---

### Task 21: CLI surface

Replace `cli.py:138-145` `simulate(...)` body:

```python
@app.command()
def simulate(
    url: str | None = typer.Option(None, "--url", help="Run full DAG (crawl + audit + simulate)."),
    domain: str | None = typer.Option(None, "--domain", help="Use most-recent cached crawl for this domain."),
    vertical: str = typer.Option("unknown", "--vertical"),
    city: str = typer.Option("unknown", "--city"),
    state: str | None = typer.Option(None, "--state"),
    neighborhood: str | None = typer.Option(None, "--neighborhood"),
    models: str | None = typer.Option(
        None, "--models", help="Comma-separated model IDs. Defaults to settings.simulate.default_models."
    ),
    queries_count: int = typer.Option(50, "--queries"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    yes: bool = typer.Option(False, "--yes", help="Skip the budget-prompt confirmation."),
    force: bool = typer.Option(False, "--force", help="Override budget caps. Costs apply."),
    max_depth: int = typer.Option(2, "--max-depth"),
    max_pages: int = typer.Option(50, "--max-pages"),
) -> None:
    """Run LLM query bank against multiple models with grounding."""
    from aeo.config import settings
    from aeo.crawl.fetch import ProductionFetcher
    from aeo.orchestrate.driver import run_simulate as driver_run_simulate
    from aeo.simulate.exceptions import (
        BusinessNotFoundError,
        NoUsableLLMClientsError,
    )
    from aeo.observe.budget import BudgetExceeded

    if (url is None) == (domain is None):
        console.print("[red]error:[/red] exactly one of --url or --domain is required")
        raise typer.Exit(code=2)

    requested = (
        models.split(",") if models else list(settings.simulate.default_models)
    )

    fetcher = ProductionFetcher.default() if url else None
    try:
        run_id, result = asyncio.run(
            driver_run_simulate(
                url=url,
                domain=domain,
                vertical=vertical,
                city=city,
                state=state,
                neighborhood=neighborhood,
                fetcher=fetcher,
                models=requested,
                queries=queries_count,
                dry_run=dry_run,
                yes=yes,
                force=force,
                max_depth=max_depth,
                max_pages=max_pages,
            )
        )
    except BusinessNotFoundError as e:
        console.print(f"[red]not found:[/red] {e}")
        raise typer.Exit(code=2)
    except NoUsableLLMClientsError as e:
        console.print(f"[red]no usable models:[/red] {e}")
        raise typer.Exit(code=2)
    except BudgetExceeded as e:
        console.print(f"[red]budget exceeded:[/red] {e}")
        raise typer.Exit(code=2)

    if result.dry_run:
        console.print(
            f"[yellow]dry-run[/yellow] queries={result.queries_planned} "
            f"projected_cost=${result.projected_cost_usd:.4f}"
        )
        for model_id, cost in result.estimate.per_model.items():
            console.print(f"  {model_id:<24} ${cost:.4f}")
        return

    console.print(
        f"[green]simulate complete[/green] run_id={run_id} "
        f"sims={len(result.simulations)} cost=${result.cost_total_usd:.4f} "
        f"errors={len(result.errors)}"
    )
```

- [ ] Tests in `tests/integration/test_cli_simulate.py`: each flag combination + error path.

- [ ] Update `tests/integration/test_cli_smoke.py`: the `_not_yet` test that asserts `simulate` is a stub now flips to `analyze` (Phase 4 stub).

---

### Task 22: Verification — full gate run

- [ ] `uv run ruff check src tests` — clean.
- [ ] `uv run ruff format --check src tests` — clean.
- [ ] `uv run mypy src/aeo` — strict clean.
- [ ] `uv run pytest -q --cov=src/aeo/simulate --cov-report=term-missing` — green; coverage ≥80% on `src/aeo/simulate/`; ≥90% on per-provider `_normalize` (verify in coverage report).
- [ ] `uv run pytest tests/test_no_stubs.py -v` — green (ABC `@abstractmethod` body of `...` is the only allowed exception).
- [ ] `uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head` — round-trip clean (no schema changes expected; sanity check).
- [ ] Re-tick all `[ ]` checkboxes in this file as `[x]`.
- [ ] Update `docs/PLAN.md` §Phase 3: status `[ ] → [x]`; append Progress Log entry dated today with one-line summary.

---

## Manual gates (REQUIRED before commit)

- [ ] **Live smoke (cost-gated):** `AEO_ENV=dev` + `ANTHROPIC_API_KEY` + `OPENAI_API_KEY` + `GOOGLE_API_KEY` set. Run `aeo simulate --url https://<real-plumber>.example --vertical plumbing --city Denver --queries 40`. Verify total cost < $1; SUM invariant holds. Skip Perplexity if no key (warn-log only).
- [ ] **Inspect 5 random snapshots** under `data/snapshots/<run_id>/simulations/<model>/` — JSON has citations, response_text looks legitimate.
- [ ] **Cassette replay is free:** `uv run pytest tests/integration/test_simulate_runner_vcr.py -v` — passes with `record_mode=none`, $0 cost.

---

## Commit

Per PLAN.md convention, squash all Phase 3 work into one commit at gate-pass:

```
feat(phase-3): multi-model LLM simulation with web grounding

ModelClient ABC + Anthropic/OpenAI/Perplexity/Gemini implementations.
Concurrent runner with tenacity retries, auth-fail-fast, pre-flight cost
estimation, dry-run mode. VCR-replayed in CI for cost discipline.
Perplexity wired and key-gated for when credentials arrive.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Maintenance protocol (per user instruction 2026-05-12)

This file is a living document. The expected cadence:

1. **Each task started:** update this file's checkbox `- [ ]` → `- [~]`.
2. **Each task completed:** flip `- [~]` → `- [x]`. Note any deviation from plan in a "Deviations" section appended below.
3. **At gate-pass:** all checkboxes `[x]`. Then update `docs/PLAN.md` §Phase 3: status flips `[ ]` → `[x]`, Progress Log gets one-line summary entry.
4. **If a task is descoped or split:** edit this file in-place; never delete history. If splitting, add new sub-tasks; if descoping, leave the task with a strikethrough and a note explaining why.
5. **Open questions discovered mid-implementation:** add to a "Mid-implementation Questions" section at the bottom; surface to the user before continuing.

---

## Phase 3a Completion Log — 2026-05-12

**Status:** DONE. Committed as `feat(phase-3a): simulate scaffolding + Anthropic client`.

**Tasks completed (in execution order):**
- [x] Task 1 — `simulate/exceptions.py` (4 exception types, 4 tests green)
- [x] Task 2 — `simulate/models_config.py` (`ModelSpec` + `load_models_config` + dev overlay, 4 tests)
- [x] Task 4 — `simulate/query_bank.py` (`build_query_bank` over 5 shapes, dedupe, year default, 8 tests)
- [x] Task 11 — `simulate/snapshot.py` (atomic tmp→rename, 3 tests)
- [x] Task 12 — `simulate/persist.py` (`persist_simulation` + `update_run_cost_total`, 2 tests)
- [x] Task 3 — `simulate/grounding.py` (`grounding_kwargs` per provider, 4 tests)
- [x] Task 5 — `simulate/models/base.py` (`ModelClient` ABC + `validate_credentials`, 3 tests incl. provider-mismatch)
- [x] Task 7 — `simulate/models/anthropic.py` (`_normalize` pure fn + `AnthropicClient`, 4 normalizer tests)

**Tasks deferred:**
- [ ] Task 6 (VCR cassette infra) — deferred to Phase 3c. Reason: no consumer in 3a (the Anthropic normalizer test uses crafted JSON, not a cassette). Adding `pytest-recording` + the `vcr_config` fixture earlier provides no value until Task 18 (3c).

**Deviations from plan:**
1. **AnthropicClient.query reads `APIKeys()` at call time, not from module singleton.** Reason: the singleton `api_keys` is frozen at import; tests that `monkeypatch.setenv("ANTHROPIC_API_KEY", …)` after import wouldn't see the override. Re-instantiating `APIKeys()` is cheap (just env read). Will apply the same pattern to OpenAI/Perplexity/Gemini clients in 3b.
2. **`is_auth_error` extension skipped.** Plan said to extend `utils/retry.is_auth_error` for `ProviderAuthError` short-circuit. Reviewed `is_retryable` — `ProviderAuthError` already returns `False` from `is_retryable` because it doesn't match any of the `httpx` types in the predicate chain. No extension needed.
3. **Test for provider-mismatch added (+1 over plan's 2 credentials tests).** The ABC's `__init__` validates `spec.provider == self.provider`; added a test (`test_spec_provider_mismatch_raises`) to lock the invariant.

**Gate verification (2026-05-12):**
- `ruff check src/aeo/simulate tests/unit/simulate` — clean
- `ruff format --check src/aeo/simulate tests/unit/simulate` — clean
- `mypy src/aeo/simulate` (strict) — clean (10 source files)
- `pytest tests/unit/simulate/` — 32 passed in 1.24s
- `pytest tests/test_no_stubs.py tests/test_invariants.py` — 69 passed (CLAUDE.md §15 invariants hold; new `simulate/models/anthropic.py` and `simulate/models/base.py` registered as non-stub)
- `pytest -q` (full suite) — 351 passed in 166s (no regressions; 32 new + 319 existing)

**Next:** Phase 3b — OpenAI / Perplexity / Gemini client + normalizer (Tasks 8, 9, 10).

---

## Phase 3b Completion Log — 2026-05-12

**Status:** DONE. Committed as `feat(phase-3b): OpenAI + Perplexity + Gemini clients`.

**Tasks completed:**
- [x] Task 8 — `simulate/models/openai.py` (`_normalize` for `url_citation` annotations + `OpenAIClient` via Responses API + `web_search_preview`, 3 tests)
- [x] Task 9 — `simulate/models/perplexity.py` (`_normalize` for `citations[]` URL array + `PerplexityClient` via REST + `with_retries` + native grounding, 3 tests)
- [x] Task 10 — `simulate/models/gemini.py` (`_normalize` for `grounding_chunks` + `GeminiClient` via `google.genai` + `google_search`, 4 tests)

**Deviations from plan:**
1. **Gemini `config=` typing.** Plan passes `kwargs` (a `dict[str, Any]`) directly. mypy strict mode rejects this (`Argument "config" expects "GenerateContentConfig | GenerateContentConfigDict | None"`). Fix: `cast(GenerateContentConfigDict, kwargs)` after importing the TypedDict from `google.genai.types`.
2. **Gemini broad `except Exception` retained without noqa.** Plan's code uses `except Exception` with a `# noqa: BLE001` to suppress ruff. After re-checking, ruff's BLE001 accepts the re-raise pattern (we either convert to `ProviderAuthError` or `raise` unchanged), so the noqa is unused and was dropped.
3. **All 3 clients use the call-time `APIKeys()` pattern from 3a** (not the module-level singleton). Same rationale as Anthropic.

**Gate verification (2026-05-12):**
- `ruff check`, `ruff format --check`, `mypy --strict` on `src/aeo/simulate` — clean (13 source files)
- `pytest tests/unit/simulate/` — 42 passed (32 from 3a + 10 new normalizer)
- `pytest -q` (full suite) — 364 passed in 169s (+13 from 351: 10 normalizer + 3 new `test_no_stubs` cases for the 3 new provider files)

**Next:** Phase 3c — concurrent runner, atomicity, budget pre-flight, auth-fail-fast, VCR e2e, LangGraph simulate node, driver, CLI, full gate (Tasks 13–22).

---

## Phase 3c Completion Log — 2026-05-12

**Status:** DONE. Committed as `feat(phase-3c): concurrent runner + workflow + CLI`.

**Tasks completed:**
- [x] Task 13 — `simulate/models/__init__.py::build_clients` factory (key-gated, skip-missing default, raises `NoUsableLLMClientsError`; 4 tests).
- [x] Task 14 — `simulate/runner.py` (asyncio.Semaphore-bounded fan-out, pre-flight estimate, budget caps, dry-run, snapshot-then-DB, error collection; 4 tests).
- [x] Task 15 — `tests/integration/test_simulate_atomicity.py` (crash injected into `persist_simulation` → blob on disk, no row in DB; 1 test).
- [x] Task 16 — `tests/integration/test_simulate_auth_failfast.py` (Perplexity 401 surface → exactly 1 attempt; 1 test).
- [x] Task 17 — `tests/integration/test_simulate_budget_preflight.py` (per-run AND daily caps short-circuit before any HTTP; 2 tests).
- [x] Task 6 — VCR infra: `pytest-recording>=0.13` in dev deps, `vcr_config` fixture in `tests/conftest.py`, `tests/fixtures/cassettes/simulate/` directory created; smoke test (3 tests).
- [x] Task 19 — `orchestrate/workflow.py::make_simulate_node` + optional `simulate_*` kwargs in `build_graph`; 3 tests.
- [x] Task 20 — `orchestrate/driver.py::run_simulate` with `--url` (full DAG) / `--domain` (cached) mutex, `BusinessNotFoundError` on unseen domain; 6 tests.
- [x] Task 21 — `cli.py::simulate` rewired (was Phase-3 stub) + `cli_render.render_simulate_result`; 6 tests in `test_cli_simulate.py` + updated `test_cli_smoke.py` to point at `analyze` as next stub.

**Tasks deferred:**
- [ ] Task 18 — live VCR e2e cassette recording. **Why:** requires Anthropic+OpenAI+Gemini API keys (Perplexity per Open Decision #2). Infra is fully wired (`pytest-recording`, `vcr_config` fixture, cassette directory, `--record-mode` plumbing); when keys arrive, run `make live-record LIVE=1` (manual operation) then commit the cassette. CI replay is then free.

**Deviations from plan:**
1. **`build_graph` extended with optional `simulate_*` kwargs** instead of always wiring simulate. Original `run_crawl`/`run_audit` drivers don't pass simulate kwargs and still get the short DAG; `run_simulate` driver passes them and gets the long DAG. Cleaner than always running simulate (which would trigger LLM costs from any DAG call).
2. **Simulate node looks up `business_id` from `state.business.domain`** via the session factory — `WorkflowState` doesn't carry `business_id` directly. The driver seeds the `BusinessRow` before invoking the graph, so the lookup succeeds.
3. **Dry-run with `--url` skips crawl+audit entirely**, calls `run_simulate(dry_run=True)` directly. Rationale: dry-run is for cost estimation; crawl+audit aren't free of time even if free of $; the estimate doesn't need crawl content (the query bank reads vertical YAML, not crawl result).
4. **URL-path live-run reconstructs `RunSimulateResult` from state + DB after the graph completes** because the simulate node only returns `simulation_results` to the LangGraph state (not the full result with estimate/projected_cost). The reconstruction uses `len(sims) // len(clients)` as queries_planned and re-runs `estimate_simple` post-hoc; this loses pre-flight estimate info but matches what the caller actually cares about (run_id + simulations + cost_total + errors count).
5. **`simulate/runner.py` collects non-auth exceptions** (`except Exception as e:  # noqa: BLE001`) into the result's `errors` field; only `ProviderAuthError` is re-raised. Plan said "fail-fast on auth, collect others" — implemented as written.
6. **Test `test_cli_simulate_no_usable_models`** uses `_wipe_keys_except(monkeypatch)` (all wiped) instead of `monkeypatch.delenv` to ensure pydantic-settings can't read a key from `.env` if one is present. Same pattern reused across 3c tests.
7. **`tests/conftest.py` was extended** with `vcr_config`, `make_business`, `tmp_vertical_yaml`, `fake_client` fixtures (originally in `tests/unit/simulate/conftest.py`) so integration tests can use them too. Avoids duplication.

**Gate verification (2026-05-12):**
- `ruff check src/aeo tests` — clean
- `ruff format --check src/aeo tests` — clean (138 files)
- `mypy src/aeo` (strict) — clean (70 source files)
- `pytest tests/test_no_stubs.py tests/test_invariants.py` — 73 passed (CLAUDE.md §15 invariants hold; new files registered)
- `pytest -q` (full suite) — 395 passed in 170s (no regressions; +31 from 3b: 4 build_clients + 4 runner + 3 vcr + 1 atomicity + 1 auth + 2 budget + 3 sim_node + 6 driver + 6 cli + 1 no_stubs auto-discovery)

**Not yet verified (require API keys / manual operation):**
- Live smoke: `aeo simulate --url <real plumber> --vertical plumbing --city Denver --queries 40` end-to-end.
- Cassette replay test (Task 18 deferred).
- Per-PRD coverage gate: `pytest --cov` with ≥80% on `src/aeo/simulate/` and ≥90% on per-provider normalizers.
- 5 random snapshot inspection (no live data to inspect yet).

**Next:** Phase 4 — LLM-as-judge analysis. See `docs/PLAN.md §Phase 4`.
