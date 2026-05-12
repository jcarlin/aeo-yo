"""Audit checker: agent-permissions.json (5 pts, fail-soft).

Per PRD §8.2: agent-permissions is an emerging spec, not yet widely adopted.
Absence is warn-not-fail.

Scoring:
    Absent → 0 pts, status="warn" (not "fail"), info-severity finding only.
    Present and parseable JSON → 5 pts, status="pass".
    Present but garbage → 0 pts, warn (still soft).
"""

from __future__ import annotations

from aeo.audit.checkers import agent_permissions

from .conftest import make_crawl


def test_absent_is_warn_not_fail() -> None:
    result = agent_permissions.check(make_crawl(agent_permissions_content=None))
    assert result.checker_id == "agent_permissions"
    assert result.points_possible == 5.0
    assert result.points_earned == 0.0
    assert result.status == "warn"
    # Only info-severity findings on absence — fail-soft means we don't shout.
    for finding in result.findings:
        assert finding.severity == "info"


def test_present_valid_passes() -> None:
    content = """{
    "version": "0.1",
    "policies": [
        {"agent": "GPTBot", "allow": ["/"]}
    ]
}
"""
    result = agent_permissions.check(make_crawl(agent_permissions_content=content))
    assert result.points_earned == 5.0
    assert result.status == "pass"


def test_present_malformed_warns_softly() -> None:
    result = agent_permissions.check(make_crawl(agent_permissions_content="{ not json"))
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert any("parse" in f.message.lower() or "json" in f.message.lower() for f in result.findings)


def test_empty_string_treated_as_absent() -> None:
    result = agent_permissions.check(make_crawl(agent_permissions_content="   \n"))
    assert result.points_earned == 0.0
    assert result.status == "warn"


def test_constants_match_checker_module() -> None:
    assert agent_permissions.CHECKER_ID == "agent_permissions"
    assert agent_permissions.POINTS_POSSIBLE == 5.0
