"""Token budget checker (10 pts, PRD §8.2).

Key pages should fit in agent context windows. Per-page score:

    <= 4000 tokens  → 1.0
    <= 8000 tokens  → 0.7
    <= 16000 tokens → 0.3
    >  16000 tokens → 0.0

Average x 10.
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "token_budget"
POINTS_POSSIBLE = 10.0

_BAND_4K = 4000
_BAND_8K = 8000
_BAND_16K = 16000


def check(crawl: CrawlResult) -> CheckResult:
    if not crawl.pages:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(severity="error", message="No pages were crawled."),
            ],
            raw_evidence={"page_count": 0},
        )

    page_scores: list[float] = []
    findings: list[Finding] = []
    for page in crawl.pages:
        score = _band_score(page.token_count)
        page_scores.append(score)
        if score < 1.0:
            findings.append(
                Finding(
                    severity="warn" if score >= 0.3 else "error",
                    message=(
                        f"{page.url} is bloated ({page.token_count} tokens)."
                    ),
                    location=page.url,
                    remediation_hint=(
                        "Split long pages, move non-essential content to subpages, "
                        "or summarize for the agent context window."
                    ),
                    raw_evidence={"token_count": page.token_count},
                )
            )

    points = (sum(page_scores) / len(page_scores)) * POINTS_POSSIBLE
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={
            "page_count": len(crawl.pages),
            "max_tokens": max(p.token_count for p in crawl.pages),
        },
    )


def _band_score(tokens: int) -> float:
    if tokens <= _BAND_4K:
        return 1.0
    if tokens <= _BAND_8K:
        return 0.7
    if tokens <= _BAND_16K:
        return 0.3
    return 0.0


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE * 0.95:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
