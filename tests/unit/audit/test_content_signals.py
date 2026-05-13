"""content_signals checker — A7, iAR-parity.

Spec: a `Content-Signal:` line in robots.txt declaring AI usage preferences,
e.g. `Content-Signal: ai-train=no, search=yes, ai-input=no`. From
https://contentsignals.org/ and the IETF draft.
"""

from __future__ import annotations

from aeo.audit.checkers import content_signals
from tests.unit.audit.conftest import make_crawl


def test_three_signals_full_credit() -> None:
    robots = (
        "User-agent: *\nAllow: /\n"
        "Content-Signal: ai-train=no, search=yes, ai-input=no\n"
    )
    result = content_signals.check(make_crawl(robots_txt_content=robots))
    assert result.points_earned == 4.0
    assert result.status == "pass"


def test_partial_signals_proportional_credit() -> None:
    robots = "User-agent: *\nAllow: /\nContent-Signal: search=yes\n"
    result = content_signals.check(make_crawl(robots_txt_content=robots))
    # 1 signal + valid syntax = 2 pts
    assert result.points_earned == 2.0
    assert result.status == "warn"


def test_missing_directive_soft_warn() -> None:
    robots = "User-agent: *\nAllow: /\n"
    result = content_signals.check(make_crawl(robots_txt_content=robots))
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert result.findings


def test_missing_robots_zero_credit() -> None:
    result = content_signals.check(make_crawl(robots_txt_content=None))
    assert result.points_earned == 0.0
    assert result.status == "warn"


def test_malformed_directive_zero_credit_with_error() -> None:
    robots = "User-agent: *\nContent-Signal: this is garbage no equals sign here\n"
    result = content_signals.check(make_crawl(robots_txt_content=robots))
    assert result.points_earned == 0.0
    assert any("malformed" in f.message.lower() or "parse" in f.message.lower() for f in result.findings)
