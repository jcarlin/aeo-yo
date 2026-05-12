"""Politeness layer (`aeo.crawl.politeness`).

Per PRD §8.1: identified User-Agent (`AEO-Auditor/1.0`), per-host rate
limit, robots.txt parsing. We LOG when robots blocks us but still proceed
under our identified UA when `respect_robots=False` so the audit can flag
the block as a finding.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from aeo.crawl import politeness


def test_user_agent_is_identified() -> None:
    """The UA must include a recognizable AEO-Auditor token + a contact URL."""
    ua = politeness.user_agent()
    assert "AEO-Auditor" in ua
    assert "http" in ua  # contact URL or similar


def test_robots_parse_allows_when_no_match() -> None:
    robots = """
User-agent: *
Disallow: /private/
"""
    parser = politeness.RobotsCheck.from_text(robots)
    assert parser.is_allowed("AEO-Auditor", "https://x.example/about/") is True
    assert parser.is_allowed("AEO-Auditor", "https://x.example/private/") is False


def test_robots_parse_blocks_specific_user_agent() -> None:
    robots = """
User-agent: AEO-Auditor
Disallow: /

User-agent: *
Allow: /
"""
    parser = politeness.RobotsCheck.from_text(robots)
    assert parser.is_allowed("AEO-Auditor", "https://x.example/about/") is False
    assert parser.is_allowed("Mozilla", "https://x.example/about/") is True


def test_respect_robots_false_overrides_block() -> None:
    robots = "User-agent: *\nDisallow: /\n"
    parser = politeness.RobotsCheck.from_text(robots, respect=False)
    assert parser.is_allowed("AEO-Auditor", "https://x.example/about/") is True


def test_robots_check_records_blocked_paths_for_audit_finding() -> None:
    """When respect=False but the parsed robots would have blocked us, we
    still want a record so the audit checker can surface it."""
    robots = "User-agent: *\nDisallow: /private/\n"
    parser = politeness.RobotsCheck.from_text(robots, respect=False)
    parser.is_allowed("AEO-Auditor", "https://x.example/private/page")
    assert "/private/page" in [u.split("example")[-1] for u in parser.would_have_blocked]


@pytest.mark.asyncio
async def test_rate_limiter_enforces_minimum_delay() -> None:
    limiter = politeness.RateLimiter(delay_ms=50)
    start = time.monotonic()
    await limiter.acquire("host.example")
    await limiter.acquire("host.example")
    await limiter.acquire("host.example")
    elapsed = time.monotonic() - start
    # Three acquires with 50ms minimum spacing → at least ~100ms (the first
    # is free, then two delays).
    assert elapsed >= 0.09, f"expected >= 90ms elapsed, got {elapsed * 1000:.1f}ms"


@pytest.mark.asyncio
async def test_rate_limiter_per_host_independent() -> None:
    limiter = politeness.RateLimiter(delay_ms=80)
    start = time.monotonic()
    await asyncio.gather(
        limiter.acquire("a.example"),
        limiter.acquire("b.example"),
    )
    elapsed = time.monotonic() - start
    # First acquire on each host is free; should be near-instant.
    assert elapsed < 0.05, f"per-host limiter contended unnecessarily ({elapsed * 1000:.1f}ms)"
