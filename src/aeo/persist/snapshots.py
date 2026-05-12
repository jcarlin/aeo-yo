"""Atomic disk-snapshot writers.

Order: write blob to disk FIRST, then insert DB row referencing the path.
On crash mid-write, an orphan blob is acceptable (reconciled by `aeo show
simulations --orphans`); an orphan DB row pointing to nothing is not.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from aeo.utils.text import sha256_short


def write_blob_atomic(target_path: Path, content: bytes | str) -> Path:
    """Write `content` to `target_path` atomically (tempfile + rename).

    Returns the final path. Creates parent dirs if missing.
    """
    target_path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8") if isinstance(content, str) else content
    with tempfile.NamedTemporaryFile(
        mode="wb",
        delete=False,
        dir=target_path.parent,
        prefix=f".{target_path.name}.",
        suffix=".tmp",
    ) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    tmp_path.replace(target_path)
    return target_path


def write_json_atomic(target_path: Path, data: dict[str, Any] | list[Any]) -> Path:
    """Write JSON-encoded `data` atomically."""
    return write_blob_atomic(target_path, json.dumps(data, indent=2, default=str))


def page_html_path(crawl_dir: Path, url: str) -> Path:
    """Compute disk path for a page's raw HTML snapshot."""
    return crawl_dir / f"{sha256_short(url)}.html"


def page_meta_path(crawl_dir: Path, url: str) -> Path:
    """Compute disk path for a page's metadata JSON (headers, timing, etc.)."""
    return crawl_dir / f"{sha256_short(url)}.meta.json"


def simulation_response_path(simulations_dir: Path, query_hash: str) -> Path:
    """Compute disk path for a raw LLM response JSON snapshot."""
    return simulations_dir / f"{query_hash}.json"


def analysis_output_path(analyses_dir: Path, simulation_id: int) -> Path:
    """Compute disk path for a judge analysis output JSON."""
    return analyses_dir / f"sim_{simulation_id}.json"
