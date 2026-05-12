"""Shared runtime helpers for view modules.

Centralizes path lookups and gives view modules a single place to grab a
DB session — keeps individual views from re-importing the same five
helpers each.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from aeo.paths import data_dir, log_dir


def todays_log_path() -> Path:
    """Path of the structured-log JSONL file for today (UTC)."""
    return log_dir() / f"{datetime.now(UTC).strftime('%Y-%m-%d')}.jsonl"


def database_path() -> Path:
    """Where SQLite lives on disk (used by 'Open DB' affordances and the clean target)."""
    return data_dir() / "aeo.db"


def checkpoints_dir() -> Path:
    """Where per-run LangGraph checkpoint sqlite files live."""
    return data_dir() / "checkpoints"


__all__ = ["checkpoints_dir", "database_path", "todays_log_path"]
