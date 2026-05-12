"""Tests for the async-coro-in-thread worker used by the UI."""

from __future__ import annotations

import asyncio
import time

import pytest

from aeo.web.streamlit.worker import WorkerResult, run_in_worker_thread


async def _ok() -> str:
    await asyncio.sleep(0.01)
    return "hello"


async def _boom() -> str:
    raise RuntimeError("kaboom")


def _wait_for_key(results: dict[str, WorkerResult], key: str, timeout: float = 2.0) -> None:
    """Spin until the worker writes the key (or fail the test)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if key in results:
            return
        time.sleep(0.01)
    pytest.fail(f"worker did not write {key!r} within {timeout}s")


def test_success_writes_worker_result_with_value() -> None:
    results: dict[str, WorkerResult] = {}
    thread = run_in_worker_thread(coro_factory=_ok, results=results, key="r1")
    thread.join(timeout=2.0)
    _wait_for_key(results, "r1")
    assert results["r1"].value == "hello"
    assert results["r1"].error is None


def test_exception_writes_worker_result_with_error() -> None:
    results: dict[str, WorkerResult] = {}
    thread = run_in_worker_thread(coro_factory=_boom, results=results, key="r2")
    thread.join(timeout=2.0)
    _wait_for_key(results, "r2")
    assert results["r2"].value is None
    assert results["r2"].error is not None
    assert "kaboom" in results["r2"].error


def test_worker_thread_is_daemon() -> None:
    """Background workers must not block process exit."""
    results: dict[str, WorkerResult] = {}
    thread = run_in_worker_thread(coro_factory=_ok, results=results, key="r3")
    assert thread.daemon is True
    thread.join(timeout=2.0)


def test_worker_result_extra_forbid() -> None:
    """WorkerResult is a boundary type — Pydantic with extra='forbid' per §15.7."""
    with pytest.raises(Exception):  # noqa: B017
        WorkerResult(value=1, error=None, surprise="x")  # type: ignore[call-arg]
