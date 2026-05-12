"""Politeness primitives for the crawler.

Three responsibilities:
    1. Identified User-Agent (PRD §8.1: `AEO-Auditor/1.0 (+contact-url)`).
    2. Per-host async rate limiter so concurrent crawl tasks against the
       same host space their requests by `delay_ms`.
    3. robots.txt parsing — by default we honor it; with `respect=False`
       we still record what *would* have been blocked so the audit checker
       can flag it as a finding.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from aeo.config import settings


def user_agent() -> str:
    """The identified User-Agent string used by every fetch in this codebase."""
    return settings.crawl.user_agent


class RobotsCheck:
    """Wraps urllib.robotparser with a respect/audit-only mode."""

    def __init__(self, parser: RobotFileParser, *, respect: bool = True) -> None:
        self._parser = parser
        self._respect = respect
        self.would_have_blocked: list[str] = []

    @classmethod
    def from_text(cls, content: str, *, respect: bool = True) -> RobotsCheck:
        parser = RobotFileParser()
        parser.parse(content.splitlines())
        return cls(parser, respect=respect)

    @classmethod
    def empty(cls, *, respect: bool = True) -> RobotsCheck:
        parser = RobotFileParser()
        parser.parse([])
        return cls(parser, respect=respect)

    def is_allowed(self, ua: str, url: str) -> bool:
        allowed = self._parser.can_fetch(ua, url)
        if not allowed and not self._respect:
            self.would_have_blocked.append(url)
            return True
        return allowed


class RateLimiter:
    """Per-host async rate limiter.

    `delay_ms` is the minimum spacing between two consecutive `acquire()`
    calls for the SAME host. Different hosts do not contend with each
    other.
    """

    def __init__(self, *, delay_ms: int = 1000) -> None:
        self._delay = delay_ms / 1000.0
        self._last_at: dict[str, float] = defaultdict(float)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    @classmethod
    def from_settings(cls) -> RateLimiter:
        return cls(delay_ms=settings.crawl.politeness_delay_ms)

    async def acquire(self, host: str) -> None:
        async with self._locks[host]:
            now = time.monotonic()
            wait = max(0.0, self._last_at[host] + self._delay - now)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_at[host] = time.monotonic()


def host_for(url: str) -> str:
    """Extract a host key for rate-limit bucketing."""
    parsed = urlparse(url)
    return parsed.netloc.lower()
