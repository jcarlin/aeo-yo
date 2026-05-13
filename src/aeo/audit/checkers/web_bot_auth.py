"""web_bot_auth checker (3 pts, iAR-parity).

Probes `/.well-known/http-message-signatures-directory` — Cloudflare's Web Bot
Auth spec for advertising acceptable bot-signing keys/methods.

Scoring:
    3 — directory present, parseable as JSON → pass
    1 — directory present but JSON-malformed → warn (server is trying)
    0 — directory absent → soft-warn (emerging spec)
"""

from __future__ import annotations

import json

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "web_bot_auth"
POINTS_POSSIBLE = 3.0


def check(crawl: CrawlResult) -> CheckResult:
    content = (crawl.web_bot_auth_directory_content or "").strip()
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
                        "Web Bot Auth directory missing at "
                        "/.well-known/http-message-signatures-directory (emerging spec)."
                    ),
                    remediation_hint=(
                        "Publish a JSON document at "
                        "/.well-known/http-message-signatures-directory declaring acceptable "
                        "bot-signing keys/methods."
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
            points_earned=1.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=f"Web Bot Auth directory failed to parse as JSON: {exc.msg}.",
                    remediation_hint="Validate the file with a JSON linter.",
                )
            ],
            raw_evidence={"present": True, "parse_error": exc.msg},
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=POINTS_POSSIBLE,
        points_possible=POINTS_POSSIBLE,
        status="pass",
        findings=[],
        raw_evidence={"present": True, "parse_error": None},
    )
