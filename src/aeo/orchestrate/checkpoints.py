"""Checkpoint path resolver + resume driver.

The SqliteSaver checkpoint DB lives at `data/checkpoints/{run_id}.sqlite`.
One DB per run keeps replay-from-clean-state safe and makes pruning trivial.
"""

from __future__ import annotations

from pathlib import Path

from aeo.paths import data_dir


def checkpoint_path_for(run_id: str) -> Path:
    """Resolve the on-disk path for a run's checkpoint DB."""
    p = data_dir() / "checkpoints"
    p.mkdir(parents=True, exist_ok=True)
    return p / f"{run_id}.sqlite"


def thread_config(run_id: str) -> dict[str, dict[str, str]]:
    """The LangGraph config dict pinning a run to its checkpoint thread."""
    return {"configurable": {"thread_id": run_id}}
