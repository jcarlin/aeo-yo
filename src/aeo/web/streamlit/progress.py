"""Parse the structlog tail file into phase-level progress events.

The Streamlit UI polls the day's `data/logs/{YYYY-MM-DD}.jsonl` once per
second and feeds each line through `LogTailParser.parse_line()`. Lines for
other runs, malformed JSON, and events we don't care about all yield
`None` so the caller can simply ignore them.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class Phase(StrEnum):
    """A workflow phase shown in the UI's progress display."""

    CRAWL = "crawl"
    AUDIT = "audit"
    SIMULATE = "simulate"
    ANALYZE = "analyze"


_Status = Literal["pending", "running", "done", "error"]


class ProgressEvent(BaseModel):
    """A single state-transition event derived from a structlog line."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    phase: Phase
    status: _Status
    detail: str = ""


_EVENT_MAP: dict[str, tuple[Phase, _Status]] = {
    # Crawl
    "crawl_run_starting": (Phase.CRAWL, "running"),
    "crawl_run_completed": (Phase.CRAWL, "done"),
    # Audit
    "audit_run_starting": (Phase.AUDIT, "running"),
    "audit_run_completed": (Phase.AUDIT, "done"),
    # Simulate
    "simulate_queries_planned": (Phase.SIMULATE, "running"),
    "simulate_preflight_estimate": (Phase.SIMULATE, "running"),
    "simulate_call_persisted": (Phase.SIMULATE, "running"),
    "simulate_call_failed": (Phase.SIMULATE, "error"),
    "simulate_complete": (Phase.SIMULATE, "done"),
    "simulate_cached_starting": (Phase.SIMULATE, "running"),
    "simulate_cached_complete": (Phase.SIMULATE, "done"),
    # Analyze
    "analyze_run_starting": (Phase.ANALYZE, "running"),
    "analyze_judge_call_persisted": (Phase.ANALYZE, "running"),
    "analyze_judge_call_failed": (Phase.ANALYZE, "error"),
    "analyze_complete": (Phase.ANALYZE, "done"),
}


def _detail_for(event: str, payload: dict[str, Any]) -> str:
    """Render a one-line human-readable detail from a known event payload."""
    if event == "crawl_run_completed":
        return f"{payload.get('pages', 0)} pages"
    if event == "audit_run_completed":
        score = payload.get("score_total")
        band = payload.get("band")
        if score is not None and band is not None:
            return f"score {score} ({band})"
        return f"score {score}" if score is not None else ""
    if event == "simulate_complete":
        return f"{payload.get('sim_count', 0)} simulations"
    if event == "simulate_call_persisted":
        model_id = payload.get("model_id", "?")
        return f"got {model_id}"
    if event == "simulate_call_failed":
        return str(payload.get("error", "call failed"))
    if event == "analyze_complete":
        n_judged = payload.get("n_judged", 0)
        n_heuristic = payload.get("n_heuristic_only", 0)
        return f"{n_judged} judged, {n_heuristic} heuristic-only"
    if event == "analyze_judge_call_persisted":
        model_id = payload.get("model_id", "?")
        return f"judged {model_id}"
    if event == "analyze_judge_call_failed":
        return str(payload.get("error", "judge failed"))
    return ""


class LogTailParser:
    """Filters and translates JSONL log lines for one run into ProgressEvents."""

    def __init__(self, *, run_id: str) -> None:
        self.run_id = run_id

    def parse_line(self, line: str) -> ProgressEvent | None:
        """Return a ProgressEvent if `line` is a recognized event for our run_id."""
        line = line.strip()
        if not line:
            return None
        try:
            payload: dict[str, Any] = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        if payload.get("run_id") != self.run_id:
            return None
        event_name = payload.get("event")
        if not isinstance(event_name, str):
            return None
        mapping = _EVENT_MAP.get(event_name)
        if mapping is None:
            return None
        phase, status = mapping
        return ProgressEvent(phase=phase, status=status, detail=_detail_for(event_name, payload))


__all__ = ["LogTailParser", "Phase", "ProgressEvent"]
