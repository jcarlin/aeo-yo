# AEO Streamlit Demo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a throwaway, password-gated Streamlit demo of the AEO Platform on Cloud Run (project `ovation-ai`, service `aeo-demo`) so partners can see Phase 1 (crawl) + Phase 2 (audit) working end-to-end, with the rest of the pipeline visibly teased as "coming soon."

**Architecture:** Single Streamlit process imports `aeo.orchestrate.driver` directly — no FastAPI tier, no separate frontend. Long audits run in a worker thread that calls `asyncio.run(run_audit(...))`; the page polls a structlog tail for progress and the SQLite DB for results. Pre-canned audits ship baked into the container image; user-triggered audits write to ephemeral `/tmp` and disappear on cold start.

**Tech stack:** Streamlit ≥1.40, existing AEO Python package, SQLAlchemy ORM (already wired), Pydantic v2 (already wired), Playwright base image, Cloud Run, GCP Secret Manager.

---

## Context

The user wants a quick, honest demo to show partners — not the production hosted product (that's `docs/HOSTING-PLAN.md`, deferred until Phase 7 ships). Phase 0 and Phase 1 are committed; Phase 2 (audit) is unstaged work in progress. The demo must:
- Show **two real phases working** (crawl + audit) end-to-end against a live URL.
- Show **three pre-canned runs** for partners who don't want to wait 1–3 min on a live audit.
- **Tease phases 3–7** as "coming soon" so the demo is honest about scope.
- Cost ~$0/month idle (scale-to-zero), bounded by a daily cap.
- Be deletable in one `gcloud run services delete` when partner conversations end.

Why Streamlit, not FastAPI + Next.js: scope. The FastAPI/Vercel path in `docs/HOSTING-PLAN.md` exists for the long-term product but is overkill for a demo where one viewer at a time is fine and the look only needs to be presentable, not polished. Streamlit gets us to "working URL" in ~1 day of work.

---

## File structure

**New (Streamlit app — `src/aeo/web/streamlit/`):**
- `app.py` — Streamlit page entry; password gate, three sections, audit subtabs. Sets `AEO_ENV=demo` BEFORE importing aeo.*.
- `auth.py` — `check_password(input, expected) -> bool` constant-time comparison.
- `budget.py` — `DemoBudgetState` Pydantic model + JSON round-trip; daily reset semantics; `record_audit(usd)`, `is_over_cap()`.
- `progress.py` — `LogTailParser`: parses `data/logs/{date}.jsonl` lines for events bound to a given `run_id`, returns `ProgressEvent` with phase + status.
- `audit_worker.py` — `start_audit_thread(*, url, vertical, city, state) -> threading.Thread`; thread calls `asyncio.run(run_audit(...))` and writes the final `(run_id, AuditResult)` or exception into a shared `dict` keyed by run_id.
- `views/saved_audits.py` — SQL-backed list + audit-detail renderer.
- `views/run_audit.py` — Form + cost preview + Confirm & Run + progress fragment.
- `views/whats_next.py` — Phase 3–7 teaser cards reading from PRD strings.
- `prd_teasers.py` — Hardcoded short blurbs per phase (Simulate / Analyze / Remediate / Report / Scan).
- `__init__.py` — empty package marker. (no module docstring needed; `test_no_stubs.py` ignores `__init__.py`.)

**New (config + infra):**
- `config/settings.demo.toml` — `[paths] data_dir = "/tmp/aeo"`, `[database] url = "sqlite:////tmp/aeo/aeo.db"`, otherwise same as `settings.toml`.
- `scripts/bake_demo_audits.py` — runs 2–3 audits against curated URLs, leaves resulting DB + snapshots under `demo/seed-data/`.
- `demo/seed-data/aeo.db` (committed) — baked SQLite from the bake script.
- `demo/seed-data/snapshots/` (committed) — matching snapshot dirs referenced by `CrawlRow.snapshot_path`.
- `Dockerfile` — multi-stage: Playwright base image, copies aeo + seed data, sets `AEO_ENV=demo`.
- `docker-entrypoint.sh` — copies `/app/demo/seed-data/aeo.db` and `/app/demo/seed-data/snapshots/` into `/tmp/aeo/`, then `exec streamlit run`.
- `.dockerignore` — excludes `data/`, `tests/`, `docs/`, `.venv/`, etc.
- `infra/cloudrun-deploy.sh` — `gcloud run deploy` with the right flags.
- `infra/secret-manager-bootstrap.sh` — idempotent `gcloud secrets create` for `AEO_DEMO_PASSWORD`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`.

**New (tests):**
- `tests/unit/web/streamlit/test_auth.py`
- `tests/unit/web/streamlit/test_budget.py`
- `tests/unit/web/streamlit/test_progress.py`
- `tests/unit/web/streamlit/test_audit_worker.py`
- `tests/integration/test_streamlit_page_imports.py` — `importlib.import_module("aeo.web.streamlit.app")` succeeds.

**Modify:**
- `src/aeo/config.py` — extend `_resolve_toml_paths` (around lines 120–123) to accept `AEO_ENV=demo` and load `config/settings.demo.toml`. One-line change.
- `pyproject.toml` — add `streamlit>=1.40,<2.0` to dependencies.

**Reuse without modification (Plan-agent-verified paths):**
- `src/aeo/orchestrate/driver.py:92-157` — `run_audit(*, url, vertical, city, state, fetcher, max_depth=3, max_pages=500) -> tuple[str, AuditResult]`. **The single call the demo needs.**
- `src/aeo/crawl/fetch.py:104-109` — `ProductionFetcher.default()`. Same fetcher the CLI uses.
- `src/aeo/persist/models.py` — `BusinessRow`, `RunRow`, `CrawlRow`, `AuditRow`, `CheckResultRow`. Read-only queries from the demo.
- `src/aeo/persist/db.py` — `get_session()`.
- `src/aeo/observe/budget.py:64-90` — `estimate_simple(...)` for the canonical cost-preview row (returns `Decimal("0.00")` for Phase 2 — the demo displays this honestly).
- `src/aeo/paths.py` — `data_dir()`, `logs_dir()`. After `AEO_ENV=demo`, these resolve to `/tmp/aeo/...`.
- `src/aeo/observe/logging.py` — structlog config; events `crawl_node_starting`, `crawl_node_completed`, `audit_node_completed` already bind `run_id` via `bind_run_id`.

---

## Important risks & how the plan handles them

1. **`RunRow.workflow_status` is never set to `completed` by `run_audit`.** Use `AuditRow.run_id == RunRow.id` join existence as the done-indicator. Don't touch the driver.
2. **`CrawlRow.snapshot_path` has integrity check (`crawl/snapshot.py:69`)**: the demo's saved-audits view must only render DB rows; never re-derive from disk. The bake script ships matching snapshots so resume/replay also works on canned runs.
3. **`AEO_ENV` must be set before `import aeo.*`**: `aeo.config` and `aeo.paths` initialize at import time. `app.py` does `os.environ.setdefault("AEO_ENV", "demo")` as line 1.
4. **`max-instances=1`**: only one audit can run at a time. The Run view checks a `st.session_state["audit_in_progress"]` flag plus a DB-level check ("is there a RunRow without a matching AuditRow newer than 5 min?") and refuses concurrent triggers with a friendly message.
5. **Streamlit refresh mid-audit kills `session_state`**: store the active `run_id` in `st.query_params` so refresh re-attaches to the running audit by re-tailing the log file.
6. **Phase 2 is unstaged**: this plan must not be committed until Phase 2 is committed. The bake script depends on `run_audit` existing on `main`.

---

## Task 1: Add `AEO_ENV=demo` config overlay

**Files:**
- Modify: `src/aeo/config.py:120-123` (`_resolve_toml_paths`)
- Create: `config/settings.demo.toml`
- Test: `tests/unit/test_config_demo_env.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_config_demo_env.py
import os
from pathlib import Path
import pytest
from aeo.config import load_settings


def test_aeo_env_demo_loads_settings_demo_toml(monkeypatch, tmp_path):
    monkeypatch.setenv("AEO_ENV", "demo")
    settings = load_settings()
    assert settings.paths.data_dir == Path("/tmp/aeo")
    assert settings.database.url == "sqlite:////tmp/aeo/aeo.db"
```

- [ ] **Step 2: Run test, confirm RED**

Run: `pytest tests/unit/test_config_demo_env.py -v`
Expected: FAIL — `settings.demo.toml` does not exist, or `_resolve_toml_paths` doesn't recognize `demo`.

- [ ] **Step 3: Create `config/settings.demo.toml`**

```toml
# Demo overlay — used by the Streamlit Cloud Run demo only.
# Inherits from settings.toml; overrides paths so writes go to Cloud Run's tmpfs.

[paths]
data_dir = "/tmp/aeo"
snapshots_dir = "/tmp/aeo/snapshots"
logs_dir = "/tmp/aeo/logs"
checkpoints_dir = "/tmp/aeo/checkpoints"

[database]
url = "sqlite:////tmp/aeo/aeo.db"

[budgets]
per_run_hard_cap_usd = "1.00"
per_batch_hard_cap_usd = "5.00"
daily_hard_cap_usd = "5.00"
```

(Copy any other sections from `config/settings.toml` that the loader requires — match the structure exactly.)

- [ ] **Step 4: Patch `_resolve_toml_paths` in `src/aeo/config.py`**

Read the existing function around lines 120–123 first. The fix is to recognize `"demo"` as a valid `AEO_ENV` value and resolve to `config/settings.demo.toml`. Likely a one-line change extending an `if env == "dev"` branch to `if env in {"dev", "demo"}`.

- [ ] **Step 5: Run test, confirm GREEN**

Run: `pytest tests/unit/test_config_demo_env.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add config/settings.demo.toml src/aeo/config.py tests/unit/test_config_demo_env.py
git commit -m "feat(config): add AEO_ENV=demo overlay for Cloud Run demo"
```

---

## Task 2: Password gate (`auth.py`)

**Files:**
- Create: `src/aeo/web/streamlit/__init__.py` (empty)
- Create: `src/aeo/web/streamlit/auth.py`
- Test: `tests/unit/web/streamlit/test_auth.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/web/streamlit/test_auth.py
import pytest
from aeo.web.streamlit.auth import check_password


def test_correct_password_returns_true():
    assert check_password("hunter2", "hunter2") is True


def test_wrong_password_returns_false():
    assert check_password("nope", "hunter2") is False


def test_empty_input_returns_false():
    assert check_password("", "hunter2") is False


def test_uses_constant_time_compare():
    # Functional check: equality semantics on long matching/non-matching strings.
    assert check_password("a" * 100, "a" * 100) is True
    assert check_password("a" * 100, "a" * 99 + "b") is False
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/unit/web/streamlit/test_auth.py -v`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement**

```python
# src/aeo/web/streamlit/auth.py
"""Password gate for the AEO Streamlit demo."""
from __future__ import annotations

import secrets


def check_password(input_value: str, expected: str) -> bool:
    """Constant-time password comparison.

    Returns False if either value is empty, otherwise compares with
    secrets.compare_digest to prevent timing attacks.
    """
    if not input_value or not expected:
        return False
    return secrets.compare_digest(input_value.encode("utf-8"), expected.encode("utf-8"))
```

```python
# src/aeo/web/streamlit/__init__.py
"""AEO Streamlit demo package — Cloud Run deployment of crawl + audit phases."""
```

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/unit/web/streamlit/test_auth.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/aeo/web/streamlit/__init__.py src/aeo/web/streamlit/auth.py tests/unit/web/streamlit/test_auth.py
git commit -m "feat(web): add password gate for Streamlit demo"
```

---

## Task 3: Demo budget tracker (`budget.py`)

**Files:**
- Create: `src/aeo/web/streamlit/budget.py`
- Test: `tests/unit/web/streamlit/test_budget.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/unit/web/streamlit/test_budget.py
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from aeo.web.streamlit.budget import DemoBudgetState, load_or_init, record_audit


def test_init_state_today_zero_spend(tmp_path: Path):
    state = load_or_init(tmp_path / "demo_budget.json", today=date(2026, 5, 12))
    assert state.day == date(2026, 5, 12)
    assert state.spent_usd == Decimal("0")
    assert state.audit_count == 0


def test_record_audit_increments(tmp_path: Path):
    path = tmp_path / "demo_budget.json"
    state = load_or_init(path, today=date(2026, 5, 12))
    state = record_audit(state, path, usd=Decimal("0.05"), today=date(2026, 5, 12))
    assert state.audit_count == 1
    assert state.spent_usd == Decimal("0.05")


def test_resets_on_new_day(tmp_path: Path):
    path = tmp_path / "demo_budget.json"
    state = load_or_init(path, today=date(2026, 5, 12))
    state = record_audit(state, path, usd=Decimal("1.00"), today=date(2026, 5, 12))
    state = load_or_init(path, today=date(2026, 5, 13))
    assert state.day == date(2026, 5, 13)
    assert state.spent_usd == Decimal("0")
    assert state.audit_count == 0


def test_over_cap_returns_true(tmp_path: Path):
    state = DemoBudgetState(day=date(2026, 5, 12), spent_usd=Decimal("4.99"), audit_count=10)
    assert state.is_over_cap(cap_usd=Decimal("5.00")) is False
    state2 = DemoBudgetState(day=date(2026, 5, 12), spent_usd=Decimal("5.00"), audit_count=11)
    assert state2.is_over_cap(cap_usd=Decimal("5.00")) is True


def test_json_round_trip(tmp_path: Path):
    path = tmp_path / "demo_budget.json"
    state = DemoBudgetState(day=date(2026, 5, 12), spent_usd=Decimal("0.42"), audit_count=3)
    path.write_text(state.model_dump_json())
    loaded = DemoBudgetState.model_validate_json(path.read_text())
    assert loaded == state
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/unit/web/streamlit/test_budget.py -v`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement**

```python
# src/aeo/web/streamlit/budget.py
"""Demo-scoped daily budget tracker.

Tracks aggregate audit count and projected $$ across all viewers in a tiny
JSON file. Resets at UTC date rollover. Separate from the real
observe.budget.BudgetCap framework, which gates LLM dollars from DB rows —
Phase 2 audits don't write LLM cost rows, so the framework is inert today.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field


class DemoBudgetState(BaseModel):
    day: date
    spent_usd: Decimal = Field(default=Decimal("0"))
    audit_count: int = 0

    def is_over_cap(self, *, cap_usd: Decimal) -> bool:
        return self.spent_usd >= cap_usd


def load_or_init(path: Path, *, today: date) -> DemoBudgetState:
    """Load state from disk; reset if the stored day is stale; init if missing."""
    if path.exists():
        state = DemoBudgetState.model_validate_json(path.read_text())
        if state.day == today:
            return state
    fresh = DemoBudgetState(day=today)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(fresh.model_dump_json())
    return fresh


def record_audit(
    state: DemoBudgetState, path: Path, *, usd: Decimal, today: date
) -> DemoBudgetState:
    """Record an audit's cost. Returns the updated state and persists to disk."""
    if state.day != today:
        state = DemoBudgetState(day=today)
    updated = DemoBudgetState(
        day=state.day,
        spent_usd=state.spent_usd + usd,
        audit_count=state.audit_count + 1,
    )
    path.write_text(updated.model_dump_json())
    return updated
```

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/unit/web/streamlit/test_budget.py -v`
Expected: PASS (all 5).

- [ ] **Step 5: Commit**

```bash
git add src/aeo/web/streamlit/budget.py tests/unit/web/streamlit/test_budget.py
git commit -m "feat(web): add demo daily budget tracker"
```

---

## Task 4: Log-tail progress parser (`progress.py`)

**Files:**
- Create: `src/aeo/web/streamlit/progress.py`
- Test: `tests/unit/web/streamlit/test_progress.py`

The driver doesn't emit progress events directly; the demo tails `logs_dir() / "{date}.jsonl"` for events bound to a given `run_id`. Plan-agent verified events: `crawl_node_starting`, `crawl_node_completed`, `audit_node_completed`.

- [ ] **Step 1: Write failing tests**

```python
# tests/unit/web/streamlit/test_progress.py
from aeo.web.streamlit.progress import LogTailParser, Phase, ProgressEvent


def test_crawl_starting_event():
    parser = LogTailParser(run_id="abc123")
    line = '{"event": "crawl_node_starting", "run_id": "abc123", "level": "info"}'
    evt = parser.parse_line(line)
    assert evt == ProgressEvent(phase=Phase.CRAWL, status="running")


def test_crawl_completed_event():
    parser = LogTailParser(run_id="abc123")
    line = '{"event": "crawl_node_completed", "run_id": "abc123", "pages_crawled": 12}'
    evt = parser.parse_line(line)
    assert evt == ProgressEvent(phase=Phase.CRAWL, status="done", detail="12 pages crawled")


def test_audit_completed_event():
    parser = LogTailParser(run_id="abc123")
    line = '{"event": "audit_node_completed", "run_id": "abc123", "score_total": 73}'
    evt = parser.parse_line(line)
    assert evt == ProgressEvent(phase=Phase.AUDIT, status="done", detail="score 73")


def test_ignores_other_run_ids():
    parser = LogTailParser(run_id="abc123")
    line = '{"event": "crawl_node_completed", "run_id": "different", "pages_crawled": 5}'
    assert parser.parse_line(line) is None


def test_ignores_irrelevant_events():
    parser = LogTailParser(run_id="abc123")
    line = '{"event": "config_loaded", "run_id": "abc123"}'
    assert parser.parse_line(line) is None


def test_malformed_json_returns_none():
    parser = LogTailParser(run_id="abc123")
    assert parser.parse_line("not json") is None
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/unit/web/streamlit/test_progress.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
# src/aeo/web/streamlit/progress.py
"""Parse AEO structlog JSON lines into UI progress events for a given run."""
from __future__ import annotations

import json
from enum import Enum

from pydantic import BaseModel


class Phase(str, Enum):
    CRAWL = "crawl"
    AUDIT = "audit"


class ProgressEvent(BaseModel):
    phase: Phase
    status: str  # "running" | "done" | "error"
    detail: str = ""


class LogTailParser:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id

    def parse_line(self, line: str) -> ProgressEvent | None:
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None
        if data.get("run_id") != self.run_id:
            return None
        event = data.get("event")
        if event == "crawl_node_starting":
            return ProgressEvent(phase=Phase.CRAWL, status="running")
        if event == "crawl_node_completed":
            pages = data.get("pages_crawled", 0)
            return ProgressEvent(phase=Phase.CRAWL, status="done", detail=f"{pages} pages crawled")
        if event == "audit_node_completed":
            score = data.get("score_total", 0)
            return ProgressEvent(phase=Phase.AUDIT, status="done", detail=f"score {score}")
        return None
```

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/unit/web/streamlit/test_progress.py -v`
Expected: PASS (all 6).

- [ ] **Step 5: Commit**

```bash
git add src/aeo/web/streamlit/progress.py tests/unit/web/streamlit/test_progress.py
git commit -m "feat(web): add log-tail progress parser"
```

---

## Task 5: Audit worker thread (`audit_worker.py`)

**Files:**
- Create: `src/aeo/web/streamlit/audit_worker.py`
- Test: `tests/unit/web/streamlit/test_audit_worker.py`

The worker calls `asyncio.run(run_audit(...))` in a fresh thread. It writes the result (or exception) into a shared `dict[str, WorkerResult]` keyed by run_id. Worker MUST NOT call `st.*` APIs — the main thread reads the dict from a `@st.fragment(run_every="1s")`.

- [ ] **Step 1: Write failing tests**

```python
# tests/unit/web/streamlit/test_audit_worker.py
import asyncio

from aeo.web.streamlit.audit_worker import WorkerResult, run_in_worker_thread


def test_worker_runs_coro_to_completion():
    results: dict[str, WorkerResult] = {}

    async def fake_coro():
        await asyncio.sleep(0.01)
        return "abc", {"score": 73}

    thread = run_in_worker_thread(
        coro_factory=fake_coro,
        results=results,
        key="run1",
    )
    thread.join(timeout=2)
    assert thread.is_alive() is False
    assert "run1" in results
    assert results["run1"].error is None
    assert results["run1"].value == ("abc", {"score": 73})


def test_worker_captures_exception():
    results: dict[str, WorkerResult] = {}

    async def failing_coro():
        raise RuntimeError("boom")

    thread = run_in_worker_thread(
        coro_factory=failing_coro,
        results=results,
        key="run2",
    )
    thread.join(timeout=2)
    assert results["run2"].value is None
    assert isinstance(results["run2"].error, RuntimeError)
    assert "boom" in str(results["run2"].error)
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/unit/web/streamlit/test_audit_worker.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
# src/aeo/web/streamlit/audit_worker.py
"""Run an async coroutine on a background thread, capture result/exception.

Used to drive aeo.orchestrate.driver.run_audit from a Streamlit page without
blocking the script-runner thread. The worker MUST NOT touch any st.* API —
the main thread polls the results dict via a Streamlit fragment.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from threading import Thread
from typing import Any, Awaitable, Callable


@dataclass
class WorkerResult:
    value: Any = None
    error: BaseException | None = None


def run_in_worker_thread(
    *,
    coro_factory: Callable[[], Awaitable[Any]],
    results: dict[str, WorkerResult],
    key: str,
) -> Thread:
    """Start a daemon thread that runs `coro_factory()` to completion.

    Result lands in `results[key]`. Caller polls `results[key].value` or
    `.error` from another thread.
    """

    def _runner() -> None:
        try:
            value = asyncio.run(coro_factory())
            results[key] = WorkerResult(value=value)
        except BaseException as exc:  # captured for UI display, not swallowed
            results[key] = WorkerResult(error=exc)

    thread = Thread(target=_runner, name=f"aeo-audit-worker-{key}", daemon=True)
    thread.start()
    return thread
```

Note: the `except BaseException` is intentional and not a CLAUDE.md §5.2 violation — the exception is **captured into a results dict** for the UI to display, not silently swallowed.

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/unit/web/streamlit/test_audit_worker.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/aeo/web/streamlit/audit_worker.py tests/unit/web/streamlit/test_audit_worker.py
git commit -m "feat(web): add audit worker thread wrapper"
```

---

## Task 6: PRD teasers + What's Next view

**Files:**
- Create: `src/aeo/web/streamlit/prd_teasers.py`
- Create: `src/aeo/web/streamlit/views/__init__.py`
- Create: `src/aeo/web/streamlit/views/whats_next.py`

- [ ] **Step 1: Write `prd_teasers.py`**

```python
# src/aeo/web/streamlit/prd_teasers.py
"""Short copy describing phases not yet implemented. Read from PRD §4."""
from __future__ import annotations

from typing import Final

TEASERS: Final[dict[str, dict[str, str]]] = {
    "simulate": {
        "title": "Simulate",
        "blurb": (
            "Run vertical/geo-specific query banks across Claude, GPT, Perplexity, "
            "and Gemini with web grounding. Measure brand mention rate and citation "
            "share across providers."
        ),
    },
    "analyze": {
        "title": "Analyze",
        "blurb": (
            "LLM-as-judge analysis of simulated responses: matched mentions, "
            "hallucination detection, sentiment, and competitor share."
        ),
    },
    "remediate": {
        "title": "Remediate",
        "blurb": (
            "Generate a remediation asset bundle: llms.txt, robots.txt, schema.json, "
            "sitemap.xml, AGENTS.md, plus a DEPLOY.md walkthrough for the client."
        ),
    },
    "report": {
        "title": "Report",
        "blurb": (
            "Sales-grade PDF: scorecard, findings, visibility data, remediation "
            "preview, expected lift. The artifact the agency hands to the SMB."
        ),
    },
    "scan": {
        "title": "Scan",
        "blurb": (
            "Bulk vertical scan: thousands of SMBs in a single run, surfacing the "
            "lowest-scoring sites for outreach. Powers the agency's lead pipeline."
        ),
    },
}
```

- [ ] **Step 2: Write `whats_next.py`**

```python
# src/aeo/web/streamlit/views/whats_next.py
"""'What's next' view: teaser cards for phases 3-7."""
from __future__ import annotations

import streamlit as st

from aeo.web.streamlit.prd_teasers import TEASERS


def render() -> None:
    st.markdown(
        "These phases are in the build plan but not yet shipped. The agency engine "
        "around the demo is a phased rollout — what you see today is crawl + audit."
    )
    for key, teaser in TEASERS.items():
        with st.container(border=True):
            st.markdown(f"### {teaser['title']}  &nbsp; `coming soon`")
            st.write(teaser["blurb"])
```

- [ ] **Step 3: Commit**

```bash
git add src/aeo/web/streamlit/prd_teasers.py src/aeo/web/streamlit/views/__init__.py src/aeo/web/streamlit/views/whats_next.py
git commit -m "feat(web): add What's Next teaser view"
```

---

## Task 7: Saved Audits view

**Files:**
- Create: `src/aeo/web/streamlit/views/saved_audits.py`

Pure read-only ORM queries — no side effects, no LLM calls. Joins `RunRow ↔ BusinessRow ↔ CrawlRow ↔ AuditRow ↔ CheckResultRow`.

- [ ] **Step 1: Implement**

```python
# src/aeo/web/streamlit/views/saved_audits.py
"""Saved Audits view — read-only render of completed runs from the baked DB."""
from __future__ import annotations

from typing import Sequence

import streamlit as st
from sqlalchemy.orm import joinedload

from aeo.persist.db import get_session
from aeo.persist.models import AuditRow, BusinessRow, CheckResultRow, CrawlRow, RunRow


def list_completed_runs() -> Sequence[RunRow]:
    """Return runs that have a matching AuditRow (the 'done' indicator)."""
    with get_session() as session:
        return (
            session.query(RunRow)
            .join(AuditRow, AuditRow.run_id == RunRow.id)
            .join(BusinessRow, BusinessRow.id == RunRow.business_id)
            .options(joinedload(RunRow.business))  # if relationship exists
            .order_by(RunRow.started_at.desc())
            .all()
        )


def render() -> None:
    runs = list_completed_runs()
    if not runs:
        st.info("No saved audits yet. (Bake script may not have been run.)")
        return

    labels = [_label(r) for r in runs]
    selected_idx = st.selectbox(
        "Pick a saved audit",
        range(len(runs)),
        format_func=lambda i: labels[i],
    )
    _render_audit(runs[selected_idx].id)


def _label(run: RunRow) -> str:
    biz = run.business  # assumes relationship; fall back to query if not
    return f"{biz.domain} — {biz.vertical or 'unknown'} ({run.started_at.date()})"


def _render_audit(run_id: str) -> None:
    with get_session() as session:
        run = session.query(RunRow).filter_by(id=run_id).one()
        crawl = session.query(CrawlRow).filter_by(run_id=run_id).one()
        audit = (
            session.query(AuditRow)
            .filter_by(run_id=run_id)
            .one()
        )
        checks = session.query(CheckResultRow).filter_by(audit_id=audit.id).all()

    tab_crawl, tab_audit, tab_simulate, tab_analyze, tab_remediate, tab_report, tab_scan = st.tabs(
        ["Crawl", "Audit", "Simulate", "Analyze", "Remediate", "Report", "Scan"]
    )

    with tab_crawl:
        _render_crawl(crawl)
    with tab_audit:
        _render_audit_findings(audit, checks)
    for tab, key in [
        (tab_simulate, "simulate"),
        (tab_analyze, "analyze"),
        (tab_remediate, "remediate"),
        (tab_report, "report"),
        (tab_scan, "scan"),
    ]:
        with tab:
            from aeo.web.streamlit.prd_teasers import TEASERS
            t = TEASERS[key]
            st.markdown(f"#### {t['title']}  `coming soon`")
            st.write(t["blurb"])


def _render_crawl(crawl: CrawlRow) -> None:
    st.metric("Pages crawled", crawl.pages_crawled)
    st.metric("Crawl duration (s)", round(crawl.crawl_duration_ms / 1000, 1))
    if crawl.metadata_json:
        st.json(crawl.metadata_json, expanded=False)


def _render_audit_findings(audit: AuditRow, checks: list[CheckResultRow]) -> None:
    st.metric("Score", f"{audit.score_total} / {audit.score_max}")
    st.metric("Band", audit.band)
    for check in sorted(checks, key=lambda c: c.points_earned / max(c.points_possible, 1)):
        with st.expander(f"{check.checker_id} — {check.points_earned}/{check.points_possible} ({check.status})"):
            if check.findings_json:
                st.json(check.findings_json, expanded=False)
```

If `RunRow.business` relationship doesn't exist on the ORM model, swap the `joinedload` for an explicit query — verify against `src/aeo/persist/models.py:39-90` first and adapt.

- [ ] **Step 2: Verify shape against actual ORM**

Run: `python -c "from aeo.persist.models import RunRow; print([c.name for c in RunRow.__table__.columns])"`
Expected: includes `id, business_id, workflow_status, started_at, completed_at, cost_total_usd, errors_json`. If `business` is not a `relationship()`, update the helper to do a separate `session.query(BusinessRow).get(run.business_id)`.

- [ ] **Step 3: Commit**

```bash
git add src/aeo/web/streamlit/views/saved_audits.py
git commit -m "feat(web): add Saved Audits view"
```

---

## Task 8: Run-on-your-site view (cost preview, trigger, progress fragment)

**Files:**
- Create: `src/aeo/web/streamlit/views/run_audit.py`

This view does the heavy UI lifting. Pseudocode:

1. Show form: URL (required), vertical, city, state.
2. On form submit, show cost preview (Phase 2 = `$0.00`) and a "Confirm & Run" button.
3. On Confirm:
   - Check `DemoBudgetState.is_over_cap` — if over, refuse with a friendly message.
   - Check `st.session_state["audit_in_progress"]` — if true, refuse with "another audit running."
   - Generate a `run_id` upfront (uuid4 hex), store in `st.query_params["run_id"]`.
   - Spawn worker via `run_in_worker_thread(coro_factory=lambda: run_audit(...), ...)`.
   - Set `st.session_state["audit_in_progress"] = True`.
4. Render a `@st.fragment(run_every=1.0)` that:
   - Tails the log file via `LogTailParser` for the active run_id.
   - Renders crawl/audit phase progress.
   - When `results[run_id].value` or `.error` is set: clear the in-progress flag, render results inline (delegate to `saved_audits._render_audit(run_id)`).

- [ ] **Step 1: Implement**

```python
# src/aeo/web/streamlit/views/run_audit.py
"""'Run on your site' view: form, cost preview, trigger, live progress."""
from __future__ import annotations

import os
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import streamlit as st

from aeo.crawl.fetch import ProductionFetcher
from aeo.orchestrate.driver import run_audit
from aeo.paths import data_dir, logs_dir
from aeo.web.streamlit.audit_worker import WorkerResult, run_in_worker_thread
from aeo.web.streamlit.budget import DemoBudgetState, load_or_init, record_audit
from aeo.web.streamlit.progress import LogTailParser, Phase, ProgressEvent
from aeo.web.streamlit.views import saved_audits


def _budget_path() -> Path:
    return data_dir() / "demo_budget.json"


def _daily_cap() -> Decimal:
    raw = os.environ.get("AEO_DEMO_DAILY_USD", "5.00")
    return Decimal(raw)


def render() -> None:
    st.markdown(
        "Enter a site URL and the agency-style metadata. We'll crawl it and run the "
        "Phase 2 audit (no LLM cost — Phase 3+ will introduce simulation spend)."
    )

    today = date.today()
    state = load_or_init(_budget_path(), today=today)
    cap = _daily_cap()
    if state.is_over_cap(cap_usd=cap):
        st.warning(
            f"Daily demo cap reached ({state.spent_usd}/{cap} USD). "
            "Try again tomorrow or use a saved audit."
        )
        return

    with st.form("audit_form"):
        url = st.text_input("URL", placeholder="https://example-plumber.com")
        col_v, col_c, col_s = st.columns(3)
        with col_v:
            vertical = st.text_input("Vertical", placeholder="plumbing")
        with col_c:
            city = st.text_input("City", placeholder="Austin")
        with col_s:
            state_input = st.text_input("State", placeholder="TX")
        submitted = st.form_submit_button("Preview cost")

    if not submitted and "audit_to_run" not in st.session_state:
        return

    if submitted:
        if not url:
            st.error("URL is required.")
            return
        st.session_state["audit_to_run"] = {
            "url": url,
            "vertical": vertical or None,
            "city": city or None,
            "state": state_input or None,
        }

    params = st.session_state.get("audit_to_run", {})
    st.write("**Projected cost:** $0.00 (crawl + audit; no LLM calls in Phase 2)")
    if st.button("Confirm & Run", disabled=st.session_state.get("audit_in_progress", False)):
        run_id = uuid.uuid4().hex
        st.query_params["run_id"] = run_id
        st.session_state["active_run_id"] = run_id
        st.session_state["audit_in_progress"] = True
        st.session_state.setdefault("audit_results", {})  # type: dict[str, WorkerResult]

        async def _coro():
            fetcher = ProductionFetcher.default()
            return await run_audit(
                url=params["url"],
                vertical=params["vertical"],
                city=params["city"],
                state=params["state"],
                fetcher=fetcher,
            )

        run_in_worker_thread(
            coro_factory=_coro,
            results=st.session_state["audit_results"],
            key=run_id,
        )
        record_audit(state, _budget_path(), usd=Decimal("0.00"), today=today)
        st.rerun()

    if st.session_state.get("audit_in_progress"):
        _render_progress_fragment()


@st.fragment(run_every=1.0)
def _render_progress_fragment() -> None:
    run_id = st.session_state.get("active_run_id")
    if not run_id:
        return
    parser = LogTailParser(run_id=run_id)
    log_path = logs_dir() / f"{date.today().isoformat()}.jsonl"
    crawl_status = "pending"
    audit_status = "pending"
    if log_path.exists():
        for line in log_path.read_text().splitlines():
            evt = parser.parse_line(line)
            if evt is None:
                continue
            if evt.phase == Phase.CRAWL:
                crawl_status = evt.status
            if evt.phase == Phase.AUDIT:
                audit_status = evt.status

    col1, col2 = st.columns(2)
    col1.metric("Crawl", crawl_status)
    col2.metric("Audit", audit_status)

    results: dict = st.session_state.get("audit_results", {})
    if run_id in results:
        result = results[run_id]
        st.session_state["audit_in_progress"] = False
        if result.error is not None:
            st.error(f"Audit failed: {result.error}")
        else:
            st.success("Audit complete.")
            saved_audits._render_audit(run_id)
```

- [ ] **Step 2: Commit**

```bash
git add src/aeo/web/streamlit/views/run_audit.py
git commit -m "feat(web): add Run-on-your-site view with progress fragment"
```

---

## Task 9: Main `app.py` (entry, password gate, section routing)

**Files:**
- Create: `src/aeo/web/streamlit/app.py`
- Test: `tests/integration/test_streamlit_page_imports.py`

- [ ] **Step 1: Write failing import-smoke test**

```python
# tests/integration/test_streamlit_page_imports.py
import importlib


def test_app_module_imports_cleanly(monkeypatch, tmp_path):
    monkeypatch.setenv("AEO_ENV", "demo")
    monkeypatch.setenv("AEO_DEMO_PASSWORD", "test-pw")
    monkeypatch.setenv("AEO_DEMO_DAILY_USD", "5.00")
    (tmp_path / "aeo").mkdir(parents=True, exist_ok=True)
    mod = importlib.import_module("aeo.web.streamlit.app")
    assert hasattr(mod, "main")
```

(Adapt the monkeypatch if `aeo.paths` resolves differently — verify against `src/aeo/paths.py` before writing the test.)

- [ ] **Step 2: Run RED**

Run: `pytest tests/integration/test_streamlit_page_imports.py -v`
Expected: FAIL — module doesn't exist.

- [ ] **Step 3: Implement**

```python
# src/aeo/web/streamlit/app.py
"""AEO Platform Streamlit demo entry point.

Cloud Run target. Sets AEO_ENV=demo before importing aeo.* so config and
paths resolve to /tmp/aeo overlays.
"""
from __future__ import annotations

import os

os.environ.setdefault("AEO_ENV", "demo")

import streamlit as st  # noqa: E402

from aeo.web.streamlit.auth import check_password  # noqa: E402
from aeo.web.streamlit.views import run_audit, saved_audits, whats_next  # noqa: E402


def _gate() -> bool:
    expected = os.environ.get("AEO_DEMO_PASSWORD")
    if not expected:
        st.error("AEO_DEMO_PASSWORD env var is not set. Refusing to render.")
        return False
    if st.session_state.get("authed"):
        return True
    with st.form("password_gate"):
        pw = st.text_input("Password", type="password")
        if st.form_submit_button("Enter") and check_password(pw, expected):
            st.session_state["authed"] = True
            st.rerun()
    return False


def main() -> None:
    st.set_page_config(page_title="AEO Platform Demo", layout="wide")
    st.title("AEO Platform — Demo")
    st.caption("Crawl + audit live. Simulate / Analyze / Remediate / Report / Scan coming soon.")

    if not _gate():
        return

    saved_tab, run_tab, next_tab = st.tabs(["Saved Audits", "Run on your site", "What's next"])
    with saved_tab:
        saved_audits.render()
    with run_tab:
        run_audit.render()
    with next_tab:
        whats_next.render()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/integration/test_streamlit_page_imports.py -v`
Expected: PASS.

- [ ] **Step 5: Local smoke**

Run: `AEO_ENV=demo AEO_DEMO_PASSWORD=local AEO_DEMO_DAILY_USD=5.00 streamlit run src/aeo/web/streamlit/app.py`
Expected: Page renders password gate at `http://localhost:8501`; entering "local" reveals the three tabs. Saved Audits tab shows the "no saved audits yet" message (bake hasn't run).

- [ ] **Step 6: Commit**

```bash
git add src/aeo/web/streamlit/app.py tests/integration/test_streamlit_page_imports.py
git commit -m "feat(web): add Streamlit app entry with password gate and section routing"
```

---

## Task 10: Bake script

**Files:**
- Create: `scripts/bake_demo_audits.py`
- Modify: `.gitignore` if needed to allow `demo/seed-data/`

The bake script runs `run_audit` against 2–3 chosen URLs (use the fixture sites under `tests/fixtures/sites/` first to keep this deterministic, plus one real small SMB site for variety). Output lands in `demo/seed-data/aeo.db` + `demo/seed-data/snapshots/`.

- [ ] **Step 1: Curate the URLs**

Decide on 2–3 sites. Recommended:
1. A `tests/fixtures/sites/wordpress/` fixture (predictable, no external dependency).
2. A `tests/fixtures/sites/squarespace/` fixture if it exists.
3. One real small SMB site (e.g., a local plumber the user picks). Confirm with user before live-fetching.

- [ ] **Step 2: Implement the script**

```python
# scripts/bake_demo_audits.py
"""Bake 2-3 demo audits into demo/seed-data/aeo.db for the Streamlit demo.

Run locally (NOT in CI). The resulting SQLite + snapshots are committed to
the repo and COPYed into the Cloud Run image.
"""
from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "demo" / "seed-data"
os.environ["AEO_ENV"] = "dev"  # bake against the dev overlay then copy

from aeo.crawl.fetch import ProductionFetcher  # noqa: E402
from aeo.orchestrate.driver import run_audit  # noqa: E402
from aeo.paths import data_dir  # noqa: E402


TARGETS = [
    {"url": "https://wordpress-fixture.local", "vertical": "plumbing", "city": "Austin", "state": "TX"},
    # add 1-2 more
]


async def main() -> None:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    fetcher = ProductionFetcher.default()
    for target in TARGETS:
        run_id, result = await run_audit(fetcher=fetcher, **target)
        print(f"baked {target['url']} -> run_id={run_id} score={result.score_total}")

    # Copy dev DB + snapshots into seed-data/ for commit.
    dev_db = data_dir() / "aeo.db"
    if dev_db.exists():
        shutil.copy(dev_db, SEED_DIR / "aeo.db")
    dev_snaps = data_dir() / "snapshots"
    if dev_snaps.exists():
        target_snaps = SEED_DIR / "snapshots"
        if target_snaps.exists():
            shutil.rmtree(target_snaps)
        shutil.copytree(dev_snaps, target_snaps)


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 3: Run the bake**

Run: `python scripts/bake_demo_audits.py`
Expected: 2-3 runs complete; `demo/seed-data/aeo.db` and `demo/seed-data/snapshots/` populated.

- [ ] **Step 4: Verify by viewing locally**

Run: `mkdir -p /tmp/aeo && cp demo/seed-data/aeo.db /tmp/aeo/aeo.db && cp -r demo/seed-data/snapshots /tmp/aeo/snapshots`
Then: `AEO_ENV=demo AEO_DEMO_PASSWORD=local streamlit run src/aeo/web/streamlit/app.py`
Expected: `http://localhost:8501` Saved Audits tab lists 2-3 entries; selecting one renders crawl + audit detail.

- [ ] **Step 5: Commit**

```bash
git add scripts/bake_demo_audits.py demo/seed-data/
git commit -m "feat(demo): add bake script and seed data for Streamlit demo"
```

---

## Task 11: Dockerfile + entrypoint

**Files:**
- Create: `Dockerfile`
- Create: `docker-entrypoint.sh`
- Create: `.dockerignore`

- [ ] **Step 1: Write Dockerfile**

```dockerfile
# Dockerfile
FROM mcr.microsoft.com/playwright/python:v1.45.0-jammy AS base

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
COPY config ./config
COPY demo/seed-data ./demo/seed-data

RUN pip install --no-cache-dir -e ".[dev]"

ENV PORT=8080
ENV AEO_ENV=demo
ENV PYTHONUNBUFFERED=1

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 8080

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["streamlit", "run", "src/aeo/web/streamlit/app.py", \
     "--server.port=8080", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
```

- [ ] **Step 2: Write entrypoint**

```bash
#!/usr/bin/env bash
# docker-entrypoint.sh — copy baked seed data into the writable /tmp overlay
# before Streamlit starts, since AEO_ENV=demo points paths.data_dir at /tmp/aeo.
set -euo pipefail

mkdir -p /tmp/aeo /tmp/aeo/snapshots /tmp/aeo/logs /tmp/aeo/checkpoints

if [[ -f /app/demo/seed-data/aeo.db ]]; then
  cp /app/demo/seed-data/aeo.db /tmp/aeo/aeo.db
fi
if [[ -d /app/demo/seed-data/snapshots ]]; then
  cp -r /app/demo/seed-data/snapshots/* /tmp/aeo/snapshots/ 2>/dev/null || true
fi

exec "$@"
```

- [ ] **Step 3: Write `.dockerignore`**

```
.venv/
venv/
__pycache__/
*.pyc
data/
.git/
.github/
.pytest_cache/
.ruff_cache/
docs/
tests/
*.md
!demo/seed-data/
```

- [ ] **Step 4: Local build + run**

Run: `docker build -t aeo-demo:local .`
Then: `docker run -p 8080:8080 -e AEO_DEMO_PASSWORD=local -e AEO_DEMO_DAILY_USD=5.00 aeo-demo:local`
Expected: Container starts, Streamlit listens on 8080; visiting `http://localhost:8080` shows the password gate; entering "local" reveals tabs; Saved Audits shows the baked runs.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile docker-entrypoint.sh .dockerignore
git commit -m "feat(demo): add Dockerfile, entrypoint, and dockerignore"
```

---

## Task 12: Cloud Run deploy

**Files:**
- Create: `infra/secret-manager-bootstrap.sh`
- Create: `infra/cloudrun-deploy.sh`

- [ ] **Step 1: Bootstrap GCP project (one-time, manual)**

```bash
#!/usr/bin/env bash
# infra/secret-manager-bootstrap.sh — one-time GCP bootstrap for the AEO demo.
set -euo pipefail

PROJECT=ovation-ai
REGION=us-central1

gcloud config set project "$PROJECT"
gcloud services enable run.googleapis.com secretmanager.googleapis.com \
  artifactregistry.googleapis.com cloudbuild.googleapis.com

for secret in AEO_DEMO_PASSWORD ANTHROPIC_API_KEY OPENAI_API_KEY GOOGLE_API_KEY; do
  gcloud secrets describe "$secret" >/dev/null 2>&1 || \
    gcloud secrets create "$secret" --replication-policy=automatic
done

echo "Now run for each secret:"
echo "  echo -n '<value>' | gcloud secrets versions add <SECRET_NAME> --data-file=-"
```

- [ ] **Step 2: Deploy script**

```bash
#!/usr/bin/env bash
# infra/cloudrun-deploy.sh — build + deploy the AEO Streamlit demo to Cloud Run.
set -euo pipefail

PROJECT=ovation-ai
REGION=us-central1
SERVICE=aeo-demo

gcloud run deploy "$SERVICE" \
  --project="$PROJECT" \
  --region="$REGION" \
  --source=. \
  --allow-unauthenticated \
  --memory=2Gi \
  --cpu=2 \
  --max-instances=1 \
  --min-instances=0 \
  --session-affinity \
  --timeout=900 \
  --port=8080 \
  --set-env-vars=AEO_ENV=demo,AEO_DEMO_DAILY_USD=5.00 \
  --set-secrets=AEO_DEMO_PASSWORD=AEO_DEMO_PASSWORD:latest,ANTHROPIC_API_KEY=ANTHROPIC_API_KEY:latest,OPENAI_API_KEY=OPENAI_API_KEY:latest,GOOGLE_API_KEY=GOOGLE_API_KEY:latest

echo "Deployed. URL:"
gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)'
```

Notes:
- `--source=.` triggers a Cloud Build using the Dockerfile.
- `--timeout=900` (15 min) gives a single audit plenty of headroom (default is 5 min).
- `--session-affinity` keeps Streamlit's websocket attached to the same instance — critical with `max-instances=1` but harmless if there's only one anyway; included for correctness.

- [ ] **Step 3: Deploy & verify**

Run: `bash infra/secret-manager-bootstrap.sh` (one-time).
Then: `bash infra/cloudrun-deploy.sh`.
Expected: Build succeeds (~5-8 min), service URL printed; visiting the URL shows password gate; full flow works.

- [ ] **Step 4: Commit**

```bash
git add infra/secret-manager-bootstrap.sh infra/cloudrun-deploy.sh
git commit -m "feat(infra): add Cloud Run deploy + Secret Manager bootstrap scripts"
```

---

## Verification (end-to-end)

After all tasks complete:

**Local (`http://localhost:8501`):**
1. `AEO_ENV=demo AEO_DEMO_PASSWORD=local AEO_DEMO_DAILY_USD=5.00 streamlit run src/aeo/web/streamlit/app.py` → page loads, password gate works, all three tabs render.
2. Saved Audits tab: select one of 2-3 baked runs; Crawl subtab shows pages_crawled + duration; Audit subtab shows score + per-check expanders with findings; the five "coming soon" subtabs render teaser copy.
3. Run-on-your-site tab: submit a URL → cost preview shows $0.00 → Confirm & Run → progress fragment ticks through Crawl: running → done → Audit: done → final report renders inline. Refresh mid-run, audit reattaches via `run_id` query param.
4. `pytest tests/unit/web/streamlit/ tests/integration/test_streamlit_page_imports.py tests/unit/test_config_demo_env.py` → all green.
5. `pytest tests/test_no_stubs.py` → still green (no `pass` / `...` / `NotImplementedError` in the new modules).

**Docker (`http://localhost:8080`):**
6. `docker build -t aeo-demo:local . && docker run -p 8080:8080 -e AEO_DEMO_PASSWORD=local -e AEO_DEMO_DAILY_USD=5.00 aeo-demo:local` → reproduces (1)–(3).

**Cloud Run (printed URL):**
7. `bash infra/cloudrun-deploy.sh` → build + deploy succeeds; printed URL is reachable.
8. Visit URL → password gate; saved audit viewing works; live audit completes in 1–3 min and renders; budget cap kicks in after spending exceeds `AEO_DEMO_DAILY_USD`.
9. `gcloud run services describe aeo-demo --region=us-central1 --format='value(spec.template.spec.containers[0].resources.limits)'` confirms `cpu=2, memory=2Gi`.
10. Cost projection in GCP billing console after 1 week shows ~$0 idle + audit-driven CPU minutes only.

**Cleanup story:**
11. `gcloud run services delete aeo-demo --project=ovation-ai --region=us-central1` and `gcloud secrets delete AEO_DEMO_PASSWORD ANTHROPIC_API_KEY OPENAI_API_KEY GOOGLE_API_KEY --project=ovation-ai` removes everything for ~$0/month carrying cost.
