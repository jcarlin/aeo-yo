"""End-to-end driver test: `orchestrate.driver.run_crawl`.

Verifies that the CLI-level driver:
  - Inserts BusinessRow + RunRow + CrawlRow
  - Persists the manifest to the snapshot dir
  - Surfaces the CrawlResult to the caller
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from aeo.crawl.ingest import FileFetcher
from aeo.orchestrate import driver
from aeo.persist.models import BusinessRow, CrawlRow, RunRow

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


@pytest.mark.usefixtures("tmp_data_dir")
async def test_run_crawl_persists_business_run_and_crawl_rows(
    in_memory_db: Session, tmp_data_dir: Path
) -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})

    run_id, crawl_result = await driver.run_crawl(
        url="https://wordpress.example/",
        vertical="plumbing",
        city="Denver",
        state="CO",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )

    assert crawl_result.pages_succeeded == 1
    assert crawl_result.business_facts.phone is not None

    biz = in_memory_db.query(BusinessRow).filter_by(domain="wordpress.example").one()
    assert biz.vertical == "plumbing"
    run = in_memory_db.query(RunRow).filter_by(id=run_id).one()
    assert run.business_id == biz.id
    crawl = in_memory_db.query(CrawlRow).filter_by(run_id=run_id).one()
    assert Path(crawl.snapshot_path).exists()  # noqa: ASYNC240 — test-only path probe
    assert (Path(crawl.snapshot_path) / "manifest.json").exists()


@pytest.mark.usefixtures("tmp_data_dir")
async def test_run_crawl_idempotent_business_row(in_memory_db: Session, tmp_data_dir: Path) -> None:
    """Two crawls on the same domain create 2 runs but only 1 business."""
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    await driver.run_crawl(
        url="https://wordpress.example/",
        vertical="plumbing",
        city="Denver",
        state="CO",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    await driver.run_crawl(
        url="https://wordpress.example/",
        vertical="plumbing",
        city="Denver",
        state="CO",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    assert in_memory_db.query(BusinessRow).count() == 1
    assert in_memory_db.query(RunRow).count() == 2
    assert in_memory_db.query(CrawlRow).count() == 2
