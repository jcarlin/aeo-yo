"""Audit checker: AGENTS.md / CLAUDE.md (5 pts).

A simple binary check: file present and non-trivial → pass. Otherwise → fail.
The crawl populates `agents_md_content` with whichever of AGENTS.md or CLAUDE.md
it discovered at the site root.
"""

from __future__ import annotations

from aeo.audit.checkers import agents_md

from .conftest import make_crawl


def test_missing_agents_md_fails() -> None:
    result = agents_md.check(make_crawl(agents_md_content=None))
    assert result.checker_id == "agents_md"
    assert result.points_possible == 5.0
    assert result.points_earned == 0.0
    assert result.status == "fail"
    assert any("missing" in f.message.lower() for f in result.findings)


def test_empty_agents_md_fails() -> None:
    result = agents_md.check(make_crawl(agents_md_content="   \n\n"))
    # Empty/whitespace-only is treated as missing.
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_trivial_agents_md_warns() -> None:
    # A nearly-empty AGENTS.md (under 100 chars) is present but not useful.
    result = agents_md.check(make_crawl(agents_md_content="# AGENTS\n"))
    assert result.points_earned == 2.0
    assert result.status == "warn"


def test_substantive_agents_md_passes() -> None:
    content = """# AGENTS.md

## Business overview
Acme Plumbing — family-owned plumber in Denver since 1998.

## Services
- Drain cleaning
- Water heater install
- Sewer line repair

## Hours
Mon-Fri 7am-7pm.
"""
    result = agents_md.check(make_crawl(agents_md_content=content))
    assert result.points_earned == 5.0
    assert result.status == "pass"


def test_constants_match_checker_module() -> None:
    assert agents_md.CHECKER_ID == "agents_md"
    assert agents_md.POINTS_POSSIBLE == 5.0
