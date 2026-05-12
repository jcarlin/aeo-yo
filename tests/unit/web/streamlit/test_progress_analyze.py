"""Streamlit progress parser must recognize the new analyze_* events."""

from __future__ import annotations

import json

from aeo.web.streamlit.progress import LogTailParser, Phase

RUN_ID = "abc123"


def _line(event: str, *, run_id: str = RUN_ID, **extra: object) -> str:
    payload: dict[str, object] = {"event": event, "run_id": run_id, "level": "info"}
    payload.update(extra)
    return json.dumps(payload)


def test_parse_analyze_run_starting_returns_analyze_running() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("analyze_run_starting"))
    assert event is not None
    assert event.phase is Phase.ANALYZE
    assert event.status == "running"


def test_parse_analyze_judge_call_persisted_returns_analyze_running() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line(
            "analyze_judge_call_persisted",
            model_id="claude-sonnet-4-6",
            query_hash="qh1",
            cost_usd="0.005",
        )
    )
    assert event is not None
    assert event.phase is Phase.ANALYZE
    assert event.status == "running"


def test_parse_analyze_judge_call_failed_returns_analyze_error() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line("analyze_judge_call_failed", error="rate limited")
    )
    assert event is not None
    assert event.phase is Phase.ANALYZE
    assert event.status == "error"
    assert "rate limited" in event.detail


def test_parse_analyze_complete_returns_analyze_done() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line("analyze_complete", n_judged=12, n_heuristic_only=3)
    )
    assert event is not None
    assert event.phase is Phase.ANALYZE
    assert event.status == "done"
    assert "12" in event.detail


def test_analyze_phase_enum_value() -> None:
    assert Phase.ANALYZE.value == "analyze"
