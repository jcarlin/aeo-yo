"""Tests for structured logging and run_id binding."""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest
import structlog

from aeo.observe.logging import bind_run_id, configure_logging, get_logger


@pytest.fixture
def captured_logs(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """Capture stderr-bound log output to a string buffer."""
    buf = io.StringIO()

    # Reset structlog config + logging handlers so configure_logging re-runs.
    structlog.reset_defaults()
    monkeypatch.setattr("aeo.observe.logging._configured", False)
    monkeypatch.setattr(sys, "stderr", buf)

    # Clear root handlers so configure_logging installs ours.
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)

    configure_logging(write_to_file=False)
    return buf


def _parse_lines(buf: io.StringIO) -> list[dict[str, object]]:
    lines = [line for line in buf.getvalue().splitlines() if line.strip()]
    return [json.loads(line) for line in lines]


def test_log_emits_json(captured_logs: io.StringIO) -> None:
    log = get_logger("test")
    log.info("hello", foo="bar")
    records = _parse_lines(captured_logs)
    assert records, "expected at least one log record"
    record = records[-1]
    assert record["event"] == "hello"
    assert record["foo"] == "bar"
    assert "timestamp" in record


def test_bind_run_id_attaches_to_logs(captured_logs: io.StringIO) -> None:
    log = get_logger("test")
    with bind_run_id("run-xyz", business_id=42):
        log.info("inside_block")
    log.info("outside_block")

    records = _parse_lines(captured_logs)
    inside = next(r for r in records if r["event"] == "inside_block")
    outside = next(r for r in records if r["event"] == "outside_block")
    assert inside["run_id"] == "run-xyz"
    assert inside["business_id"] == 42
    assert "run_id" not in outside  # unbound after block exits


def test_configure_is_idempotent(captured_logs: io.StringIO) -> None:
    # Already configured by fixture; second call is a no-op.
    configure_logging(write_to_file=False)
    log = get_logger("test")
    log.info("once")
    records = _parse_lines(captured_logs)
    assert len(records) == 1
