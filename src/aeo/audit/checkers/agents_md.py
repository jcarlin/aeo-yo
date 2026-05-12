"""AGENTS.md / CLAUDE.md checker (5 pts, PRD §8.2).

Scoring:
    0 — file missing or empty/whitespace-only → fail
    2 — present but trivial (< 100 non-whitespace chars) → warn
    5 — substantive (>= 100 non-whitespace chars) → pass
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "agents_md"
POINTS_POSSIBLE = 5.0
_SUBSTANTIVE_CHARS = 100


def check(crawl: CrawlResult) -> CheckResult:
    content = (crawl.agents_md_content or "").strip()
    if not content:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="AGENTS.md (or CLAUDE.md) is missing.",
                    remediation_hint=(
                        "Publish AGENTS.md at the site root with business overview, "
                        "service taxonomy, NAP, hours, and the queries this business answers."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    non_ws_chars = sum(1 for c in content if not c.isspace())
    if non_ws_chars < _SUBSTANTIVE_CHARS:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=2.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=f"AGENTS.md is too short ({non_ws_chars} chars).",
                    remediation_hint=(
                        "Flesh out AGENTS.md with business overview, services, hours, NAP, "
                        "and the customer queries this business is the right answer for."
                    ),
                )
            ],
            raw_evidence={"present": True, "char_count": non_ws_chars},
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=5.0,
        points_possible=POINTS_POSSIBLE,
        status="pass",
        findings=[],
        raw_evidence={"present": True, "char_count": non_ws_chars},
    )
