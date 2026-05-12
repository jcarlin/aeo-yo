"""Audit checker: robots.txt (10 pts).

Scoring (sums to 10):
    3 — file exists
    5 — does not block GPTBot, ClaudeBot, PerplexityBot, Google-Extended, OAI-SearchBot
        (1pt per bot not blocked)
    1 — Sitemap: directive present
    1 — at least one explicit Allow rule
"""

from __future__ import annotations

from aeo.audit.checkers import robots_txt

from .conftest import make_crawl


def test_missing_robots_txt_is_full_fail() -> None:
    crawl = make_crawl(robots_txt_content=None)
    result = robots_txt.check(crawl)
    assert result.checker_id == "robots_txt"
    assert result.points_possible == 10.0
    assert result.points_earned == 0.0
    assert result.status == "fail"
    assert any("missing" in f.message.lower() for f in result.findings)


def test_robots_blocking_all_ai_bots_scores_only_file_exists() -> None:
    content = """User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: PerplexityBot
Disallow: /

User-agent: Google-Extended
Disallow: /

User-agent: OAI-SearchBot
Disallow: /
"""
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # File exists (3pts) but blocks every named AI bot (-5pts) and no sitemap, no Allow.
    assert result.points_earned == 3.0
    assert result.status == "fail"
    # Every blocked bot must surface as a finding.
    blocked_names = {"GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "OAI-SearchBot"}
    finding_text = " ".join(f.message for f in result.findings)
    for name in blocked_names:
        assert name in finding_text


def test_robots_with_partial_ai_block_partial_score() -> None:
    """Blocking only GPTBot earns 4 of 5 'not-blocking' points."""
    content = "User-agent: GPTBot\nDisallow: /\n"
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # exists(3) + 4 of 5 not-blocking + no sitemap + no explicit Allow = 7
    assert result.points_earned == 7.0
    assert result.status == "warn"


def test_wildcard_disallow_blocks_every_bot() -> None:
    content = "User-agent: *\nDisallow: /\n"
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # User-agent: * Disallow: / blocks AI bots too. exists(3) only.
    assert result.points_earned == 3.0
    assert result.status == "fail"


def test_perfect_robots_full_score() -> None:
    content = """User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: OAI-SearchBot
Allow: /

Sitemap: https://example.com/sitemap.xml
"""
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    assert result.points_earned == 10.0
    assert result.status == "pass"
    assert result.findings == []


def test_robots_with_sitemap_only_extra_credit() -> None:
    content = """User-agent: *
Disallow: /admin/

Sitemap: https://example.com/sitemap.xml
"""
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # exists(3) + 5 not-blocking + 1 sitemap + 0 explicit Allow = 9
    assert result.points_earned == 9.0
    assert result.status == "warn"


def test_robots_explicit_allow_credits_one_point() -> None:
    content = """User-agent: *
Disallow: /admin/
Allow: /
"""
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # exists(3) + 5 not-blocking + 0 sitemap + 1 explicit-allow = 9
    assert result.points_earned == 9.0


def test_robots_with_no_user_agent_groups() -> None:
    """A robots.txt with only a Sitemap line and no User-agent groups still scores."""
    content = "Sitemap: https://example.com/sitemap.xml\n"
    result = robots_txt.check(make_crawl(robots_txt_content=content))
    # exists(3) + 5 not-blocking (no groups -> no blocks) + sitemap(1) + no allow(0) = 9
    assert result.points_earned == 9.0
    assert result.status == "warn"


def test_constants_match_checker_module() -> None:
    assert robots_txt.CHECKER_ID == "robots_txt"
    assert robots_txt.POINTS_POSSIBLE == 10.0
