"""mcp_server_card checker (4 pts, iAR-parity).

Probes `/.well-known/mcp/server-card.json` (plus two legacy candidates handled
in `_fetch_auxiliary_files`) — SEP-1649 / SEP-2127 MCP Server Card spec.

Scoring:
    4 — card present, JSON valid, has serverInfo (name+version) AND capabilities
    2 — card present, JSON valid, missing one of the required keys → warn
    1 — card present but JSON-malformed → warn
    0 — card absent → soft-warn (emerging spec)
"""

from __future__ import annotations

import json

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "mcp_server_card"
POINTS_POSSIBLE = 4.0


def check(crawl: CrawlResult) -> CheckResult:
    content = (crawl.mcp_server_card_content or "").strip()
    if not content:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="info",
                    message="MCP Server Card not found at /.well-known/mcp/server-card.json (emerging spec).",
                    remediation_hint=(
                        "Publish a Server Card describing the MCP server: serverInfo (name, "
                        "version), transport endpoint, capabilities. See SEP-2127."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    try:
        card = json.loads(content)
    except json.JSONDecodeError as exc:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=1.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=f"MCP Server Card failed to parse as JSON: {exc.msg}.",
                    remediation_hint="Validate the file with a JSON linter.",
                )
            ],
            raw_evidence={"present": True, "parse_error": exc.msg},
        )

    has_server_info = (
        isinstance(card, dict)
        and isinstance(card.get("serverInfo"), dict)
        and "name" in card["serverInfo"]
        and "version" in card["serverInfo"]
    )
    has_capabilities = isinstance(card, dict) and "capabilities" in card

    if has_server_info and has_capabilities:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=POINTS_POSSIBLE,
            points_possible=POINTS_POSSIBLE,
            status="pass",
            findings=[],
            raw_evidence={"present": True, "complete": True},
        )

    missing = []
    if not has_server_info:
        missing.append("serverInfo.name+version")
    if not has_capabilities:
        missing.append("capabilities")

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=2.0,
        points_possible=POINTS_POSSIBLE,
        status="warn",
        findings=[
            Finding(
                severity="warn",
                message=f"MCP Server Card is missing required keys: {missing}.",
                remediation_hint=(
                    "Add the missing keys per SEP-2127 — serverInfo.name, serverInfo.version, "
                    "and a capabilities object."
                ),
            )
        ],
        raw_evidence={"present": True, "missing": missing},
    )
