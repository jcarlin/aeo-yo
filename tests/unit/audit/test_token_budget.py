"""Audit checker: token budget (10 pts).

Key pages should fit comfortably in agent context windows (<8K tokens).
For each crawled page, compute a per-page score:
    - <= 4000 tokens → 1.0  (well under target)
    - <= 8000 tokens → 0.7  (acceptable)
    - <= 16000 tokens → 0.3 (bloated, but recoverable)
    - > 16000 tokens → 0.0
Average across pages x 10.
"""

from __future__ import annotations

import math

from aeo.audit.checkers import token_budget

from .conftest import make_crawl, make_page


def test_no_pages_fails() -> None:
    result = token_budget.check(make_crawl(pages=[]))
    assert result.checker_id == "token_budget"
    assert result.points_possible == 10.0
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_all_pages_under_4k_full_score() -> None:
    pages = [make_page(url=f"https://x.com/{i}", token_count=1000) for i in range(3)]
    result = token_budget.check(make_crawl(pages=pages))
    assert math.isclose(result.points_earned, 10.0)
    assert result.status == "pass"


def test_acceptable_band_partial() -> None:
    pages = [make_page(token_count=7000)]
    result = token_budget.check(make_crawl(pages=pages))
    assert math.isclose(result.points_earned, 7.0)


def test_bloated_band() -> None:
    pages = [make_page(token_count=12000)]
    result = token_budget.check(make_crawl(pages=pages))
    assert math.isclose(result.points_earned, 3.0)
    assert any(
        "bloat" in f.message.lower() or "token" in f.message.lower() for f in result.findings
    )


def test_extreme_bloat_zero() -> None:
    pages = [make_page(token_count=30000)]
    result = token_budget.check(make_crawl(pages=pages))
    assert math.isclose(result.points_earned, 0.0)
    assert result.status == "fail"


def test_average_of_mixed_pages() -> None:
    pages = [
        make_page(url="https://x.com/a", token_count=1000),  # 1.0
        make_page(url="https://x.com/b", token_count=7000),  # 0.7
        make_page(url="https://x.com/c", token_count=12000),  # 0.3
    ]
    result = token_budget.check(make_crawl(pages=pages))
    # avg = (1.0 + 0.7 + 0.3) / 3 = 0.666… → 6.6666…
    assert math.isclose(result.points_earned, (1.0 + 0.7 + 0.3) / 3.0 * 10.0)


def test_bloated_page_surfaces_individual_finding() -> None:
    pages = [
        make_page(url="https://x.com/bloat", token_count=20000),
        make_page(url="https://x.com/ok", token_count=2000),
    ]
    result = token_budget.check(make_crawl(pages=pages))
    bloated_findings = [
        f for f in result.findings if "bloat" in f.location or "x.com/bloat" in f.location
    ]
    assert bloated_findings


def test_constants_match_checker_module() -> None:
    assert token_budget.CHECKER_ID == "token_budget"
    assert token_budget.POINTS_POSSIBLE == 10.0
