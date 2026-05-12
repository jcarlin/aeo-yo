"""Run an async coroutine inside a daemon thread.

Streamlit's main script thread cannot await long-running coroutines without
blocking the UI. Trigger flows hand the coro factory to
`run_in_worker_thread` and poll a shared `results` dict from a fragment.

The function is intentionally tiny and free of Streamlit imports so it is
testable in isolation.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from threading import Thread
from typing import Any

from pydantic import BaseModel, ConfigDict


class WorkerResult(BaseModel):
    """The outcome of one background coroutine.

    `value` and `error` are mutually exclusive — exactly one is non-None
    after the worker thread completes.
    """

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    value: Any = None
    error: str | None = None


def run_in_worker_thread(
    *,
    coro_factory: Callable[[], Coroutine[Any, Any, Any]],
    results: dict[str, WorkerResult],
    key: str,
) -> Thread:
    """Spawn a daemon thread that runs `coro_factory()` to completion.

    On success, writes `results[key] = WorkerResult(value=...)`. On any
    exception, writes `results[key] = WorkerResult(error=str(exc))`. The
    thread is daemonized so Python exit is never blocked by a stuck call.
    """

    def _runner() -> None:
        try:
            value: Any = asyncio.run(coro_factory())
            results[key] = WorkerResult(value=value)
        except BaseException as exc:  # noqa: BLE001 — captured for the UI to display
            results[key] = WorkerResult(error=f"{type(exc).__name__}: {exc}")

    thread = Thread(target=_runner, daemon=True, name=f"aeo-worker-{key}")
    thread.start()
    return thread


__all__ = ["WorkerResult", "run_in_worker_thread"]
