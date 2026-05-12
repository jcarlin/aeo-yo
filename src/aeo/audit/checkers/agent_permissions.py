"""agent-permissions.json checker (5 pts, fail-soft, PRD §8.2).

Per PRD §8.2: agent-permissions is an emerging spec, not yet widely adopted.
Absence is **warn-not-fail**: 0pts, status="warn", info-severity finding only.
Present and parseable → full 5pts. Present but garbage → 0pts, warn (still soft).
"""

from __future__ import annotations

import json

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "agent_permissions"
POINTS_POSSIBLE = 5.0


def check(crawl: CrawlResult) -> CheckResult:
    content = (crawl.agent_permissions_content or "").strip()
    if not content:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="info",
                    message=(
                        "agent-permissions.json is not present "
                        "(emerging spec — bonus when adopted)."
                    ),
                    remediation_hint=(
                        "When the agent-permissions spec stabilizes, publish "
                        "agent-permissions.json at the site root to opt into agent traffic."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    try:
        json.loads(content)
    except json.JSONDecodeError as exc:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=f"agent-permissions.json failed to parse as JSON: {exc.msg}.",
                    remediation_hint="Validate the file with a JSON linter.",
                )
            ],
            raw_evidence={"present": True, "parse_error": exc.msg},
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=5.0,
        points_possible=POINTS_POSSIBLE,
        status="pass",
        findings=[],
        raw_evidence={"present": True, "parse_error": None},
    )
