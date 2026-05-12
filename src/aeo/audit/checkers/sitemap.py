"""sitemap.xml checker (5 pts, PRD §8.2).

Scoring (sums to 5):
    3 — sitemap.xml present at the site root
    1 — parses as valid XML rooted in `<urlset>` or `<sitemapindex>`
    1 — referenced from robots.txt via a `Sitemap:` directive
"""

from __future__ import annotations

from xml.etree import ElementTree as ET

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "sitemap"
POINTS_POSSIBLE = 5.0

_VALID_ROOT_TAGS: frozenset[str] = frozenset({"urlset", "sitemapindex"})


def check(crawl: CrawlResult) -> CheckResult:
    content = crawl.sitemap_xml_content
    if content is None:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="sitemap.xml is missing.",
                    remediation_hint=(
                        "Publish a sitemap.xml at the site root listing all crawlable URLs "
                        "with lastmod dates."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    findings: list[Finding] = []
    points = 3.0  # exists

    is_valid = _is_valid_sitemap_xml(content)
    if is_valid:
        points += 1.0
    else:
        findings.append(
            Finding(
                severity="warn",
                message="sitemap.xml is not valid XML or not a urlset/sitemapindex.",
                remediation_hint=(
                    "Regenerate sitemap.xml conforming to https://www.sitemaps.org/protocol.html."
                ),
            )
        )

    referenced = _robots_references_sitemap(crawl.robots_txt_content)
    if referenced:
        points += 1.0
    else:
        findings.append(
            Finding(
                severity="warn",
                message="robots.txt does not reference the sitemap.",
                remediation_hint="Append `Sitemap: https://<domain>/sitemap.xml` to robots.txt.",
            )
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={
            "present": True,
            "is_valid_xml": is_valid,
            "referenced_in_robots": referenced,
        },
    )


def _is_valid_sitemap_xml(content: str) -> bool:
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return False
    tag = root.tag
    # Strip namespace if present: `{http://...}urlset` → `urlset`.
    if "}" in tag:
        tag = tag.split("}", 1)[1]
    return tag in _VALID_ROOT_TAGS


def _robots_references_sitemap(robots_content: str | None) -> bool:
    if not robots_content:
        return False
    return any(
        line.strip().lower().startswith("sitemap:")
        for line in robots_content.splitlines()
    )


def _status_from_points(points: float) -> CheckStatus:
    # Once present, the minimum reachable score is 3.0 (60% threshold), so
    # this checker never returns "fail" — that's covered by the early-return
    # path when sitemap.xml is absent.
    return "pass" if points >= POINTS_POSSIBLE else "warn"
