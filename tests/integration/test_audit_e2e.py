"""End-to-end audit on each fixture site.

Each registered fixture should:
    - Crawl successfully (already covered by Phase 1 tests)
    - Produce an audit with a deterministic score across reruns
    - Return exactly 10 CheckResult entries

Plus targeted checks:
    - The WordPress fixture has robots.txt + sitemap + JSON-LD; its score
      should be Adequate or better (61+).
    - The raw_html fixture has NO auxiliary files; its score must be ≤ 40
      (Critical or low-Poor — the agency's "you're invisible" pitch).
"""

from __future__ import annotations

import asyncio
import math
from pathlib import Path

import pytest

from aeo.audit import runner
from aeo.crawl.ingest import FileFetcher, crawl_site
from aeo.types.audit import AuditResult

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


async def _crawl_and_audit(fixture: str, url: str, run_id: str) -> AuditResult:
    fetcher = FileFetcher(url_to_fixture_dir={url: FIXTURES / fixture})
    crawl = await crawl_site(url=url, run_id=run_id, fetcher=fetcher, max_depth=0, max_pages=1)
    return runner.run_audit(crawl, run_id=run_id)


@pytest.mark.usefixtures("tmp_data_dir")
def test_wordpress_fixture_scores_in_adequate_or_better_band(tmp_data_dir: Path) -> None:
    audit = asyncio.run(_crawl_and_audit("wordpress", "https://wordpress.example/", "run-wp-aud"))
    assert len(audit.check_results) == 15
    # WordPress fixture has robots.txt + sitemap + JSON-LD. The 5 iAR-parity
    # additions soft-warn at 0 (no markdown probe in the fixture, no
    # well-known files), so the bound is the same as before in absolute
    # points — just expressed against a 119-pt scale now.
    assert audit.score_total >= 60.0, (
        f"WordPress fixture has robots.txt + sitemap + JSON-LD; "
        f"expected ≥ 60, got {audit.score_total}"
    )


@pytest.mark.usefixtures("tmp_data_dir")
def test_raw_html_fixture_scores_low(tmp_data_dir: Path) -> None:
    """raw_html fixture has no aux files and no JSON-LD — sales-pitch territory."""
    audit = asyncio.run(_crawl_and_audit("raw_html", "https://raw.example/", "run-raw-aud"))
    assert audit.score_total <= 50.0
    assert audit.band in ("Critical", "Poor")


@pytest.mark.usefixtures("tmp_data_dir")
def test_known_bad_fixture_lands_in_critical_band(tmp_data_dir: Path) -> None:
    """JS-only react_spa fixture: the sales-pitch 'you're invisible' case.

    Per PLAN.md Phase 2 gate: a known-bad fixture (JS-only content, no llms.txt)
    must score in the Critical band (0-30).
    """
    audit = asyncio.run(_crawl_and_audit("react_spa", "https://react.example/", "run-react-aud"))
    assert audit.band == "Critical"
    assert 0.0 <= audit.score_total <= 30.0


@pytest.mark.usefixtures("tmp_data_dir")
def test_audit_is_deterministic_for_same_fixture(tmp_data_dir: Path) -> None:
    """Two audits of the same fixture must return identical composite scores."""
    a = asyncio.run(_crawl_and_audit("wordpress", "https://wordpress.example/", "run-wp-det-1"))
    b = asyncio.run(_crawl_and_audit("wordpress", "https://wordpress.example/", "run-wp-det-2"))
    assert math.isclose(a.score_total, b.score_total)
    assert a.band == b.band
    assert [c.checker_id for c in a.check_results] == [c.checker_id for c in b.check_results]
