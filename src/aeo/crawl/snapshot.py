"""Atomic crawl-snapshot writer.

Contract (PRD §8.1 / Risk R7 mitigation):
    1. Per-page blobs are written to disk first (atomic temp+rename).
    2. The CrawlResult manifest is written to disk next.
    3. The CrawlRow DB row referencing `snapshot_dir` is inserted LAST.

If a failure occurs between blob-on-disk and DB-insert, the blob survives as
an orphan (acceptable; reconciled by `aeo show simulations --orphans` in
Phase 8). An orphan DB row pointing at nothing is forbidden — this module
guarantees the DB row only exists when its referenced disk state exists.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from aeo.persist.models import CrawlRow
from aeo.persist.snapshots import (
    page_html_path,
    page_meta_path,
    write_blob_atomic,
    write_json_atomic,
)
from aeo.types.crawl import CrawlResult


class SnapshotIntegrityError(Exception):
    """A CrawlResult references blobs that do not exist on disk."""


def write_page_blob(
    *,
    crawl_dir: Path,
    url: str,
    html: str,
    meta: dict[str, Any],
) -> tuple[Path, Path]:
    """Persist one page's raw HTML and metadata sidecar.

    Returns the (html_path, meta_path) tuple. Path layout is content-hashed
    on URL so re-fetching the same URL overwrites in place.
    """
    crawl_dir.mkdir(parents=True, exist_ok=True)
    html_path = page_html_path(crawl_dir, url)
    meta_path = page_meta_path(crawl_dir, url)
    write_blob_atomic(html_path, html)
    write_json_atomic(meta_path, meta)
    return html_path, meta_path


def persist_crawl(
    *,
    session: Session,
    business_id: int,
    run_id: str,
    crawl_result: CrawlResult,
) -> CrawlRow:
    """Persist a complete CrawlResult: manifest on disk, then CrawlRow in DB.

    Raises:
        SnapshotIntegrityError: if any PageSnapshot's html_path is missing on
            disk. The DB is left untouched in that case.
    """
    missing = [p.html_path for p in crawl_result.pages if not p.html_path.exists()]
    if missing:
        raise SnapshotIntegrityError(
            f"Refusing to persist crawl: {len(missing)} page blob(s) missing on disk "
            f"(first: {missing[0]})"
        )

    crawl_result.snapshot_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = crawl_result.snapshot_dir / "manifest.json"
    manifest = json.loads(crawl_result.model_dump_json())
    write_json_atomic(manifest_path, manifest)

    row = CrawlRow(
        run_id=run_id,
        snapshot_path=str(crawl_result.snapshot_dir),
        pages_crawled=crawl_result.pages_succeeded,
        crawl_duration_ms=crawl_result.crawl_duration_ms,
        metadata_json={
            "domain": crawl_result.domain,
            "pages_attempted": crawl_result.pages_attempted,
            "business_facts": manifest["business_facts"],
        },
    )
    session.add(row)
    session.flush()
    return row
