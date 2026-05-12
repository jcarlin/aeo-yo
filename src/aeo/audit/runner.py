"""Audit runner — orchestrates all 10 checkers on a CrawlResult.

Each checker is a pure `(CrawlResult) -> CheckResult` function. The runner
calls each in registry order, collects results, and assembles an `AuditResult`
with composite score + band.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import ModuleType

from aeo.audit import scoring
from aeo.audit.checkers import (
    agent_permissions,
    agents_md,
    llms_txt,
    nap_consistency,
    robots_txt,
    schema_org,
    semantic,
    sitemap,
    ssr,
    token_budget,
)
from aeo.observe.logging import get_logger
from aeo.types.audit import AuditResult
from aeo.types.crawl import CrawlResult

log = get_logger(__name__)

CHECKERS: tuple[ModuleType, ...] = (
    robots_txt,
    llms_txt,
    agents_md,
    ssr,
    semantic,
    token_budget,
    schema_org,
    sitemap,
    nap_consistency,
    agent_permissions,
)


def run_audit(crawl: CrawlResult, *, run_id: str) -> AuditResult:
    """Run every registered checker on `crawl` and return a composite AuditResult."""
    results = [checker.check(crawl) for checker in CHECKERS]
    total = scoring.total_points(results)
    band = scoring.band_for(total)
    log.info(
        "audit_complete",
        run_id=run_id,
        score_total=total,
        band=band,
        checker_count=len(results),
    )
    return AuditResult(
        run_id=run_id,
        score_total=total,
        score_max=scoring.MAX_SCORE,
        band=band,
        check_results=results,
        completed_at=datetime.now(UTC),
    )
