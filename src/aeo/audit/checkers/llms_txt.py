"""llms.txt checker (15 pts, PRD §8.2).

Conformance to llmstxt.org spec. Scoring sums to 15:
    5 — file exists
    4 — has an H1 title at the top of the file
    3 — has at least one markdown link entry
    3 — has at least one H2 section AND at least one entry carries a token-count
        annotation (e.g., `: 320 tokens`)
"""

from __future__ import annotations

import re

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "llms_txt"
POINTS_POSSIBLE = 15.0

_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
_TOKEN_COUNT_RE = re.compile(r"\d+\s*tokens?", re.IGNORECASE)
_H1_RE = re.compile(r"^\s*#\s+.+$")
_H2_RE = re.compile(r"^\s*##\s+.+$")


def check(crawl: CrawlResult) -> CheckResult:
    content = crawl.llms_txt_content
    if content is None:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="llms.txt is missing — agents can't discover priority pages.",
                    remediation_hint=(
                        "Publish a llms.txt at the site root with an H1 title, optional "
                        "blockquote summary, and H2 sections of markdown link entries with "
                        "token counts (see https://llmstxt.org/)."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    findings: list[Finding] = []
    points = 5.0  # exists

    has_h1 = _has_h1(content)
    if has_h1:
        points += 4.0
    else:
        findings.append(
            Finding(
                severity="error",
                message="llms.txt has no H1 title at the top.",
                remediation_hint="Begin llms.txt with `# <Site Name>`.",
            )
        )

    entry_count = len(_LINK_RE.findall(content))
    if entry_count >= 1:
        points += 3.0
    else:
        findings.append(
            Finding(
                severity="error",
                message="llms.txt has no markdown link entries.",
                remediation_hint=(
                    "Add markdown link entries like `- [Services](https://example.com/services)`."
                ),
            )
        )

    has_h2 = any(_H2_RE.match(line) for line in content.splitlines())
    has_token_counts = bool(_TOKEN_COUNT_RE.search(content))
    if has_h2 and has_token_counts:
        points += 3.0
    else:
        if not has_h2:
            findings.append(
                Finding(
                    severity="warn",
                    message="llms.txt has no H2 sections.",
                    remediation_hint="Group entries under H2 headings (`## Services`, `## Optional`).",
                )
            )
        if not has_token_counts:
            findings.append(
                Finding(
                    severity="warn",
                    message="llms.txt entries have no token-count annotations.",
                    remediation_hint=(
                        "Annotate entries with their token count, e.g., "
                        "`[Services](url): 320 tokens`."
                    ),
                )
            )

    status = _status_from_points(points)
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=status,
        findings=findings,
        raw_evidence={
            "present": True,
            "has_h1": has_h1,
            "entry_count": entry_count,
            "has_h2_section": has_h2,
            "has_token_counts": has_token_counts,
        },
    )


def _has_h1(content: str) -> bool:
    for line in content.splitlines():
        if not line.strip():
            continue
        return bool(_H1_RE.match(line))
    return False


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
