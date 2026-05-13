"""End-to-end driver test for `orchestrate.driver.run_audit`.

Verifies:
    - BusinessRow + RunRow + CrawlRow + AuditRow + CheckResultRow persisted
    - run_audit returns the AuditResult to the caller
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from aeo.crawl.ingest import FileFetcher
from aeo.orchestrate import driver
from aeo.persist.models import (
    AuditRow,
    BusinessRow,
    CheckResultRow,
    CrawlRow,
    RunRow,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


@pytest.mark.usefixtures("tmp_data_dir")
async def test_run_audit_persists_audit_and_check_result_rows(
    in_memory_db: Session, tmp_data_dir: Path
) -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})

    run_id, audit = await driver.run_audit(
        url="https://wordpress.example/",
        vertical="plumbing",
        city="Denver",
        state="CO",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )

    assert audit.run_id == run_id
    assert len(audit.check_results) == 15

    biz = in_memory_db.query(BusinessRow).filter_by(domain="wordpress.example").one()
    assert biz.vertical == "plumbing"
    in_memory_db.query(RunRow).filter_by(id=run_id).one()
    in_memory_db.query(CrawlRow).filter_by(run_id=run_id).one()
    audit_row = in_memory_db.query(AuditRow).filter_by(run_id=run_id).one()
    assert audit_row.score_total == pytest.approx(audit.score_total)
    assert audit_row.band == audit.band
    # 15 CheckResult rows linked to this audit (10 PRD §8.2 + 5 iAR-parity)
    cr_count = in_memory_db.query(CheckResultRow).filter_by(audit_id=audit_row.id).count()
    assert cr_count == 15
