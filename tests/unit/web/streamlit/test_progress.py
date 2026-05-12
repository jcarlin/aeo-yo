"""Tests for the structlog-tail → ProgressEvent parser used by the UI."""

from __future__ import annotations

import json

import pytest

from aeo.web.streamlit.progress import LogTailParser, Phase, ProgressEvent

RUN_ID = "abc123"
OTHER_RUN_ID = "zzz999"


def _line(event: str, *, run_id: str = RUN_ID, **extra: object) -> str:
    """Render a structlog-shaped JSON line."""
    payload: dict[str, object] = {"event": event, "run_id": run_id, "level": "info"}
    payload.update(extra)
    return json.dumps(payload)


def test_parse_crawl_start_returns_crawl_running() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("crawl_run_starting"))
    assert event == ProgressEvent(phase=Phase.CRAWL, status="running", detail="")


def test_parse_crawl_complete_returns_crawl_done_with_page_count() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("crawl_run_completed", pages=12))
    assert event is not None
    assert event.phase is Phase.CRAWL
    assert event.status == "done"
    assert "12" in event.detail


def test_parse_audit_complete_returns_audit_done_with_score() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line("audit_run_completed", score_total=73, band="Adequate")
    )
    assert event is not None
    assert event.phase is Phase.AUDIT
    assert event.status == "done"
    assert "73" in event.detail


def test_parse_simulate_preflight_returns_simulate_running() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("simulate_preflight_estimate"))
    assert event is not None
    assert event.phase is Phase.SIMULATE
    assert event.status == "running"


def test_parse_simulate_complete_returns_simulate_done() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("simulate_complete", sim_count=24))
    assert event is not None
    assert event.phase is Phase.SIMULATE
    assert event.status == "done"
    assert "24" in event.detail


def test_parse_call_failed_returns_error() -> None:
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line("simulate_call_failed", error="rate limited")
    )
    assert event is not None
    assert event.phase is Phase.SIMULATE
    assert event.status == "error"


def test_other_run_id_returns_none() -> None:
    """Events from a different run_id must not bleed into this parser."""
    event = LogTailParser(run_id=RUN_ID).parse_line(
        _line("crawl_run_completed", run_id=OTHER_RUN_ID, pages=5)
    )
    assert event is None


def test_unrelated_event_returns_none() -> None:
    """Logger noise we don't care about should be ignored."""
    event = LogTailParser(run_id=RUN_ID).parse_line(_line("some_internal_debug_event"))
    assert event is None


def test_malformed_json_returns_none() -> None:
    """A partially-written log line must not crash the parser."""
    assert LogTailParser(run_id=RUN_ID).parse_line("{not valid json") is None
    assert LogTailParser(run_id=RUN_ID).parse_line("") is None


def test_progress_event_is_pydantic_with_extra_forbid() -> None:
    """ProgressEvent is a boundary type — must be Pydantic with extra='forbid' per §15.7."""
    with pytest.raises(Exception):  # noqa: B017 — pydantic raises ValidationError; tolerate import
        ProgressEvent(phase=Phase.CRAWL, status="running", surprise_field="x")  # type: ignore[call-arg]
