"""Crawl snapshot writer (`aeo.crawl.snapshot`).

Verifies the PRD §8.1 atomicity contract: blobs to disk FIRST, DB row LAST.
On failure between those two steps, an orphan blob is acceptable, but an
orphan DB row pointing at nothing is forbidden.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from aeo.crawl import snapshot as crawl_snapshot
from aeo.persist.models import BusinessRow, CrawlRow, RunRow
from aeo.types.business import BusinessFacts
from aeo.types.crawl import CrawlResult, PageSnapshot


@pytest.fixture
def seeded_business_and_run(in_memory_db: Session) -> tuple[Session, BusinessRow, RunRow]:
    business = BusinessRow(
        domain="denverdrains.example", name="Denver Drain Pros", vertical="plumbing", city="Denver"
    )
    in_memory_db.add(business)
    in_memory_db.flush()
    run = RunRow(id="run-abc", business_id=business.id)
    in_memory_db.add(run)
    in_memory_db.flush()
    return in_memory_db, business, run


def _make_crawl_result(snapshot_dir: Path, *, run_id: str = "run-abc") -> CrawlResult:
    started = datetime.now(UTC)
    page_html_path = snapshot_dir / "abc123.html"
    page = PageSnapshot(
        url="https://denverdrains.example/",
        canonical_url="https://denverdrains.example/",
        title="Denver Drain Pros",
        status_code=200,
        fetch_duration_ms=120,
        rendered=True,
        html_path=page_html_path,
        markdown="# Denver Drain Pros\n\nPlumbing and drain cleaning.",
        token_count=42,
    )
    return CrawlResult(
        run_id=run_id,
        domain="denverdrains.example",
        pages=[page],
        no_js_pages={},
        business_facts=BusinessFacts(
            phone="3035550142", address="1820 Welton St, Denver, CO 80202"
        ),
        snapshot_dir=snapshot_dir,
        crawl_duration_ms=500,
        pages_attempted=1,
        pages_succeeded=1,
        started_at=started,
        completed_at=started,
    )


def test_write_page_blob_writes_html_and_meta(tmp_path: Path) -> None:
    crawl_dir = tmp_path / "crawl"
    html_path, meta_path = crawl_snapshot.write_page_blob(
        crawl_dir=crawl_dir,
        url="https://denverdrains.example/",
        html="<html><body>hi</body></html>",
        meta={"status_code": 200, "fetch_duration_ms": 120},
    )
    assert html_path.exists()
    assert meta_path.exists()
    assert html_path.read_text() == "<html><body>hi</body></html>"
    assert '"status_code": 200' in meta_path.read_text()


def test_write_page_blob_idempotent_same_url(tmp_path: Path) -> None:
    crawl_dir = tmp_path / "crawl"
    html_path_a, _ = crawl_snapshot.write_page_blob(
        crawl_dir=crawl_dir, url="https://x.example/a", html="v1", meta={}
    )
    html_path_b, _ = crawl_snapshot.write_page_blob(
        crawl_dir=crawl_dir, url="https://x.example/a", html="v2", meta={}
    )
    assert html_path_a == html_path_b
    assert html_path_b.read_text() == "v2"


def test_persist_crawl_writes_manifest_then_db_row(
    tmp_path: Path, seeded_business_and_run: tuple[Session, BusinessRow, RunRow]
) -> None:
    session, business, run = seeded_business_and_run
    snapshot_dir = tmp_path / "snap"
    snapshot_dir.mkdir()
    # Page blob must exist on disk before persist_crawl is called.
    crawl_snapshot.write_page_blob(
        crawl_dir=snapshot_dir,
        url="https://denverdrains.example/",
        html="<html></html>",
        meta={},
    )
    cr = _make_crawl_result(snapshot_dir, run_id=run.id)
    # The page's html_path must point at the actual blob we wrote.
    cr.pages[0].html_path = snapshot_dir / next(snapshot_dir.glob("*.html")).name

    row = crawl_snapshot.persist_crawl(
        session=session, business_id=business.id, run_id=run.id, crawl_result=cr
    )
    assert isinstance(row, CrawlRow)
    assert row.run_id == run.id
    assert Path(row.snapshot_path) == snapshot_dir
    assert row.pages_crawled == 1

    manifest_path = snapshot_dir / "manifest.json"
    assert manifest_path.exists()
    text = manifest_path.read_text()
    assert "denverdrains.example" in text
    assert "1820 Welton St" in text


def test_persist_crawl_refuses_when_referenced_blob_missing(
    tmp_path: Path, seeded_business_and_run: tuple[Session, BusinessRow, RunRow]
) -> None:
    session, business, run = seeded_business_and_run
    snapshot_dir = tmp_path / "snap"
    snapshot_dir.mkdir()
    cr = _make_crawl_result(snapshot_dir, run_id=run.id)
    # cr.pages[0].html_path points at a file that does NOT exist
    with pytest.raises(crawl_snapshot.SnapshotIntegrityError):
        crawl_snapshot.persist_crawl(
            session=session, business_id=business.id, run_id=run.id, crawl_result=cr
        )
    # And nothing was written to the DB.
    assert session.query(CrawlRow).count() == 0


def test_persist_crawl_db_failure_leaves_blobs_on_disk(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    seeded_business_and_run: tuple[Session, BusinessRow, RunRow],
) -> None:
    session, business, run = seeded_business_and_run
    snapshot_dir = tmp_path / "snap"
    snapshot_dir.mkdir()
    crawl_snapshot.write_page_blob(
        crawl_dir=snapshot_dir,
        url="https://denverdrains.example/",
        html="<html></html>",
        meta={},
    )
    cr = _make_crawl_result(snapshot_dir, run_id=run.id)
    cr.pages[0].html_path = snapshot_dir / next(snapshot_dir.glob("*.html")).name

    # Force the DB insert to fail AFTER the manifest is written to disk.
    real_add = session.add

    def exploding_add(obj: object) -> None:  # type: ignore[no-untyped-def]
        if isinstance(obj, CrawlRow):
            raise RuntimeError("simulated DB failure")  # noqa: TRY004 — simulating a DB error, not a type check
        real_add(obj)

    monkeypatch.setattr(session, "add", exploding_add)

    with pytest.raises(RuntimeError, match="simulated DB failure"):
        crawl_snapshot.persist_crawl(
            session=session, business_id=business.id, run_id=run.id, crawl_result=cr
        )

    # Blobs survived (orphan blobs are OK, reconciled in Phase 8).
    assert (snapshot_dir / "manifest.json").exists()
    assert any(snapshot_dir.glob("*.html"))
    # No orphan DB row.
    assert session.query(CrawlRow).count() == 0


def test_persist_crawl_writes_manifest_before_db_insert(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    seeded_business_and_run: tuple[Session, BusinessRow, RunRow],
) -> None:
    """Verify ordering: manifest.json on disk *before* session.add is called."""
    session, business, run = seeded_business_and_run
    snapshot_dir = tmp_path / "snap"
    snapshot_dir.mkdir()
    crawl_snapshot.write_page_blob(
        crawl_dir=snapshot_dir,
        url="https://denverdrains.example/",
        html="<html></html>",
        meta={},
    )
    cr = _make_crawl_result(snapshot_dir, run_id=run.id)
    cr.pages[0].html_path = snapshot_dir / next(snapshot_dir.glob("*.html")).name

    manifest_path = snapshot_dir / "manifest.json"
    assert not manifest_path.exists()

    real_add = session.add
    observations: list[bool] = []

    def observing_add(obj: object) -> None:  # type: ignore[no-untyped-def]
        if isinstance(obj, CrawlRow):
            observations.append(manifest_path.exists())
        real_add(obj)

    monkeypatch.setattr(session, "add", observing_add)
    crawl_snapshot.persist_crawl(
        session=session, business_id=business.id, run_id=run.id, crawl_result=cr
    )
    assert observations == [True], "manifest must exist on disk before DB insert"
