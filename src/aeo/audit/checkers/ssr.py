"""Server-side render coverage checker (15 pts, PRD §8.2).

Agents typically don't execute JS. We compare each crawled page's rendered
markdown against the matching no-JS markdown. The ratio measures how much
content an agent can see from a single fetch.

    page_score = min(len(no_js_markdown) / len(rendered_markdown), 1.0)
    total = mean(page_scores) * 15
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult, PageSnapshot

CHECKER_ID = "ssr"
POINTS_POSSIBLE = 15.0


def check(crawl: CrawlResult) -> CheckResult:
    if not crawl.pages:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="No pages were crawled — SSR coverage cannot be measured.",
                    remediation_hint=(
                        "Investigate antibot blocks or fetch failures, then re-run audit."
                    ),
                )
            ],
            raw_evidence={"page_count": 0},
        )

    findings: list[Finding] = []
    page_scores: list[float] = []
    js_only_pages: list[str] = []

    for page in crawl.pages:
        no_js = crawl.no_js_pages.get(page.url)
        score = _page_ssr_score(page, no_js)
        page_scores.append(score)
        if score < 0.5:
            js_only_pages.append(page.url)

    mean_score = sum(page_scores) / len(page_scores)
    points = mean_score * POINTS_POSSIBLE

    if js_only_pages:
        findings.append(
            Finding(
                severity="error" if mean_score < 0.2 else "warn",
                message=(
                    f"{len(js_only_pages)} page(s) have JS-dependent content "
                    "invisible to agents."
                ),
                remediation_hint=(
                    "Render critical content server-side or pre-render the page. "
                    "Agents typically fetch one HTML response — JS-injected content is lost."
                ),
                raw_evidence={"affected_urls": js_only_pages[:10]},
            )
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={
            "mean_ratio": mean_score,
            "page_count": len(crawl.pages),
            "js_only_count": len(js_only_pages),
        },
    )


def _page_ssr_score(rendered: PageSnapshot, no_js: PageSnapshot | None) -> float:
    rendered_text = rendered.markdown or ""
    if not rendered_text:
        return 0.0
    if no_js is None:
        return 0.0
    no_js_text = no_js.markdown or ""
    ratio = len(no_js_text) / len(rendered_text)
    return min(ratio, 1.0)


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE * 0.95:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
