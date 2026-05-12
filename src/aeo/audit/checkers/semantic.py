"""Semantic structure checker (10 pts, PRD §8.2).

Per-page sub-scores (out of 10):
    3 — exactly one H1
    4 — no heading-level skips (e.g., H2 → H4)
    3 — non-trivial markdown body (>= 50 non-whitespace chars)
Total = mean of per-page sub-scores across crawled pages.
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult, Heading, PageSnapshot

CHECKER_ID = "semantic"
POINTS_POSSIBLE = 10.0
_SUBSTANTIVE_BODY_CHARS = 50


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

    findings: list[Finding] = []
    page_scores: list[float] = []
    h1_offenders: list[str] = []
    skip_offenders: list[str] = []
    body_offenders: list[str] = []

    for page in crawl.pages:
        page_score, problems = _score_page(page)
        page_scores.append(page_score)
        if "h1" in problems:
            h1_offenders.append(page.url)
        if "skip" in problems:
            skip_offenders.append(page.url)
        if "body" in problems:
            body_offenders.append(page.url)

    if h1_offenders:
        findings.append(
            Finding(
                severity="warn",
                message=f"{len(h1_offenders)} page(s) lack exactly one H1.",
                remediation_hint="Use exactly one H1 per page; nest sections under H2+.",
                raw_evidence={"affected_urls": h1_offenders[:10]},
            )
        )
    if skip_offenders:
        findings.append(
            Finding(
                severity="warn",
                message=f"{len(skip_offenders)} page(s) skip heading levels.",
                remediation_hint="Don't jump from H2 directly to H4 — use sequential levels.",
                raw_evidence={"affected_urls": skip_offenders[:10]},
            )
        )
    if body_offenders:
        findings.append(
            Finding(
                severity="warn",
                message=f"{len(body_offenders)} page(s) have empty or trivial bodies.",
                raw_evidence={"affected_urls": body_offenders[:10]},
            )
        )

    points = sum(page_scores) / len(page_scores)
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={
            "page_count": len(crawl.pages),
            "h1_offender_count": len(h1_offenders),
            "skip_offender_count": len(skip_offenders),
            "body_offender_count": len(body_offenders),
        },
    )


def _score_page(page: PageSnapshot) -> tuple[float, set[str]]:
    problems: set[str] = set()
    score = 0.0

    h1_count = sum(1 for h in page.headings if h.level == 1)
    if h1_count == 1:
        score += 3.0
    else:
        problems.add("h1")

    if _heading_levels_sequential(page.headings):
        score += 4.0
    else:
        problems.add("skip")

    body = (page.markdown or "")
    if sum(1 for c in body if not c.isspace()) >= _SUBSTANTIVE_BODY_CHARS:
        score += 3.0
    else:
        problems.add("body")

    return score, problems


def _heading_levels_sequential(headings: list[Heading]) -> bool:
    """No skips (e.g., H2 → H4). A page with no headings is vacuously fine."""
    prev_level = 0
    for h in headings:
        if prev_level and h.level > prev_level + 1:
            return False
        prev_level = h.level
    return True


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE * 0.95:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
