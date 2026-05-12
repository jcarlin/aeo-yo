"""Atomic snapshot writer for raw LLM responses.

Writes to a tmp file first, then renames into place. Combined with the
runner's snapshot-then-DB ordering, this guarantees: if a snapshot blob
exists on disk, the response was fully written before any DB row was
attempted; if a DB row exists, the blob also exists.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aeo.paths import run_simulations_dir


def write_response_snapshot(
    *, run_id: str, model_id: str, query_hash: str, raw: dict[str, Any]
) -> Path:
    """Atomically write `raw` JSON to `<snapshot_dir>/<run_id>/simulations/<model>/<hash>.json`."""
    final = run_simulations_dir(run_id, model_id) / f"{query_hash}.json"
    tmp = final.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, default=str), encoding="utf-8")
    tmp.replace(final)
    return final
