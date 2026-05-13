"""Audit runner — orchestrates all 15 checkers on a CrawlResult.

Each checker is a pure `(CrawlResult) -> CheckResult` function. The runner
calls each in registry order, collects results, and assembles an `AuditResult`
with composite score + band. As of May 2026 the registry covers the original
10 PRD §8.2 checkers plus 5 iAR-parity agent-protocol checks (see
docs/IAR-PARITY-HYBRID-PLAN.md).
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import ModuleType

from aeo.audit import scoring
from aeo.audit.checkers import (
    agent_permissions,
    agent_skills_index,
    agents_md,
    content_signals,
    llms_txt,
    markdown_negotiation,
    mcp_server_card,
    nap_consistency,
    robots_txt,
    schema_org,
    semantic,
    sitemap,
    ssr,
    token_budget,
    web_bot_auth,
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
    # iAR-parity additions (Part A of IAR-PARITY-HYBRID-PLAN).
    markdown_negotiation,
    content_signals,
    web_bot_auth,
    mcp_server_card,
    agent_skills_index,
)


def run_audit(crawl: CrawlResult, *, run_id: str) -> AuditResult:
    """Run every registered checker on `crawl` and return a composite AuditResult."""
    results = [checker.check(crawl) for checker in CHECKERS]
    total = scoring.total_points(results)
    score_max = scoring.max_score(CHECKERS)
    band = scoring.band_for(total, max_score=score_max)
    log.info(
        "audit_complete",
        run_id=run_id,
        score_total=total,
        score_max=score_max,
        band=band,
        checker_count=len(results),
    )
    return AuditResult(
        run_id=run_id,
        score_total=total,
        score_max=score_max,
        band=band,
        check_results=results,
        completed_at=datetime.now(UTC),
    )
