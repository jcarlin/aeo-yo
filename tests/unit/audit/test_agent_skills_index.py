"""agent_skills_index checker — A10, iAR-parity."""

from __future__ import annotations

import json

from aeo.audit.checkers import agent_skills_index
from tests.unit.audit.conftest import make_crawl


def _valid_index() -> str:
    return json.dumps(
        {
            "$schema": "https://agentskills.io/v0.2.0/index.json",
            "skills": [
                {
                    "name": "lookup_business_hours",
                    "type": "tool",
                    "description": "Returns business hours for the site.",
                    "url": "https://example.com/skills/hours.md",
                    "sha256": "a" * 64,
                }
            ],
        }
    )


def test_valid_index_full_credit() -> None:
    result = agent_skills_index.check(make_crawl(agent_skills_index_content=_valid_index()))
    assert result.points_earned == 4.0
    assert result.status == "pass"


def test_partial_index_partial_credit() -> None:
    """Skills array exists but entries missing sha256 → 2pt warn."""
    payload = json.dumps(
        {
            "$schema": "https://agentskills.io/v0.2.0/index.json",
            "skills": [
                {
                    "name": "x",
                    "type": "tool",
                    "description": "x",
                    "url": "https://example.com/x.md",
                }
            ],
        }
    )
    result = agent_skills_index.check(make_crawl(agent_skills_index_content=payload))
    assert result.points_earned == 2.0
    assert result.status == "warn"


def test_missing_soft_warn() -> None:
    result = agent_skills_index.check(make_crawl(agent_skills_index_content=None))
    assert result.points_earned == 0.0
    assert result.status == "warn"


def test_invalid_json_partial_credit() -> None:
    result = agent_skills_index.check(make_crawl(agent_skills_index_content="not json"))
    assert result.points_earned == 1.0
    assert result.status == "warn"
