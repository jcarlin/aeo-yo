"""Structured JSON logging via structlog.

Per PRD §8.10: every log line carries `run_id`, `module`, `business_id` (when known).
Sinks to stderr (always) and `data/logs/{YYYY-MM-DD}.jsonl` when configured.

Use `bind_run_id()` as a context manager around any workflow node to propagate
the run_id across log calls. Use `get_logger(__name__)` per module.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

import structlog
from structlog.contextvars import bind_contextvars, unbind_contextvars

from aeo.paths import log_dir

_configured = False


def _utc_isoformat(
    _: Any, __: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Add a UTC ISO 8601 `timestamp` to every event."""
    event_dict["timestamp"] = datetime.now(UTC).isoformat()
    return event_dict


def configure_logging(*, level: str = "INFO", write_to_file: bool = True) -> None:
    """Configure structlog. Idempotent — safe to call multiple times.

    `write_to_file=False` is useful for tests (stderr only).
    """
    global _configured
    if _configured:
        return

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if write_to_file:
        log_path = log_dir() / f"{datetime.now(UTC).strftime('%Y-%m-%d')}.jsonl"
        handlers.append(logging.FileHandler(log_path, encoding="utf-8"))

    logging.basicConfig(
        format="%(message)s",
        handlers=handlers,
        level=getattr(logging, level.upper(), logging.INFO),
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            _utc_isoformat,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a logger. Auto-configures if not yet done."""
    if not _configured:
        configure_logging()
    return structlog.get_logger(name)  # type: ignore[no-any-return]


@contextmanager
def bind_run_id(run_id: str, **extra: object) -> Iterator[None]:
    """Bind `run_id` (and any extras) to the contextvars for the duration of the block.

    Every log line within the block will carry these bindings automatically.
    """
    keys = {"run_id": run_id, **extra}
    bind_contextvars(**keys)
    try:
        yield
    finally:
        unbind_contextvars(*keys.keys())
