"""agent_skills_index checker (4 pts, iAR-parity).

Probes `/.well-known/agent-skills/index.json` (+ legacy `/.well-known/skills/index.json`)
per the Cloudflare Agent Skills Discovery RFC v0.2.0.

Scoring:
    4 — index present, JSON valid, has $schema + skills[] with required fields
        (name, type, description, url, sha256) on each entry
    2 — index present, JSON valid, but at least one entry missing required keys
        OR `$schema` missing → warn
    1 — index present but JSON-malformed → warn
    0 — index absent → soft-warn (emerging spec)
"""

from __future__ import annotations

import json
from typing import Any

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "agent_skills_index"
POINTS_POSSIBLE = 4.0
_REQUIRED_SKILL_KEYS: tuple[str, ...] = ("name", "type", "description", "url", "sha256")


def check(crawl: CrawlResult) -> CheckResult:
    content = (crawl.agent_skills_index_content or "").strip()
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
                        "Agent Skills index not found at /.well-known/agent-skills/index.json "
                        "(emerging spec)."
                    ),
                    remediation_hint=(
                        "Publish an index listing every skill with name, type, description, "
                        "url, and a sha256 digest. See agentskills.io v0.2.0."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    try:
        index = json.loads(content)
    except json.JSONDecodeError as exc:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=1.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=f"Agent Skills index failed to parse as JSON: {exc.msg}.",
                    remediation_hint="Validate the file with a JSON linter.",
                )
            ],
            raw_evidence={"present": True, "parse_error": exc.msg},
        )

    has_schema = isinstance(index, dict) and bool(index.get("$schema"))
    skills = index.get("skills") if isinstance(index, dict) else None
    missing_required = _missing_skill_keys(skills) if isinstance(skills, list) else ["skills[]"]

    if has_schema and isinstance(skills, list) and skills and not missing_required:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=POINTS_POSSIBLE,
            points_possible=POINTS_POSSIBLE,
            status="pass",
            findings=[],
            raw_evidence={"present": True, "complete": True, "skill_count": len(skills)},
        )

    issues = []
    if not has_schema:
        issues.append("missing $schema")
    if missing_required:
        issues.append(f"skill entries missing keys: {missing_required[:3]}")
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=2.0,
        points_possible=POINTS_POSSIBLE,
        status="warn",
        findings=[
            Finding(
                severity="warn",
                message=f"Agent Skills index is incomplete: {'; '.join(issues)}.",
                remediation_hint=(
                    "Per agentskills.io v0.2.0 each skill needs name, type, description, url, "
                    "sha256, and the index needs a top-level $schema."
                ),
            )
        ],
        raw_evidence={"present": True, "missing": issues},
    )


def _missing_skill_keys(skills: list[Any]) -> list[str]:
    """Return the missing-keys complaint for the first bad skill, or [] if all clean."""
    for i, skill in enumerate(skills):
        if not isinstance(skill, dict):
            return [f"skills[{i}] is not an object"]
        missing = [k for k in _REQUIRED_SKILL_KEYS if not skill.get(k)]
        if missing:
            return [f"skills[{i}] missing {missing}"]
    return []
