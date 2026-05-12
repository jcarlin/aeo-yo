"""Audit checker: semantic structure (10 pts).

Per page heuristics:
    - exactly one H1 (3 pts)
    - no heading-level skips (e.g., H2 → H4) (4 pts)
    - has a non-trivial markdown body (3 pts)

Total = 10 pts x average across pages.
"""

from __future__ import annotations

import math

from aeo.audit.checkers import semantic
from aeo.types.crawl import Heading

from .conftest import make_crawl, make_page


def test_no_pages_fails() -> None:
    result = semantic.check(make_crawl(pages=[]))
    assert result.checker_id == "semantic"
    assert result.points_possible == 10.0
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_perfect_page_full_score() -> None:
    headings = [
        Heading(level=1, text="Home"),
        Heading(level=2, text="Services"),
        Heading(level=3, text="Drain Cleaning"),
        Heading(level=2, text="Contact"),
    ]
    page = make_page(headings=headings, markdown="Plenty of body text " * 30)
    result = semantic.check(make_crawl(pages=[page]))
    assert math.isclose(result.points_earned, 10.0)
    assert result.status == "pass"


def test_zero_h1_fails_h1_subscore() -> None:
    headings = [Heading(level=2, text="Services")]
    page = make_page(
        headings=headings,
        markdown="Plenty of body text " * 30,
    )
    result = semantic.check(make_crawl(pages=[page]))
    # No H1 (-3), no skips (4), body (3) = 7
    assert math.isclose(result.points_earned, 7.0)
    assert any("h1" in f.message.lower() for f in result.findings)


def test_multiple_h1_fails_h1_subscore() -> None:
    headings = [Heading(level=1, text="A"), Heading(level=1, text="B")]
    page = make_page(headings=headings, markdown="Body " * 50)
    result = semantic.check(make_crawl(pages=[page]))
    assert math.isclose(result.points_earned, 7.0)


def test_heading_level_skip_fails_skip_subscore() -> None:
    headings = [
        Heading(level=1, text="Home"),
        Heading(level=2, text="A"),
        Heading(level=4, text="Skip!"),
    ]
    page = make_page(headings=headings, markdown="Body " * 50)
    result = semantic.check(make_crawl(pages=[page]))
    # H1(3) + no-skip(0, skipped) + body(3) = 6
    assert math.isclose(result.points_earned, 6.0)
    assert any("skip" in f.message.lower() for f in result.findings)


def test_empty_markdown_fails_body_subscore() -> None:
    headings = [Heading(level=1, text="Hi")]
    page = make_page(headings=headings, markdown="")
    result = semantic.check(make_crawl(pages=[page]))
    # H1(3) + no-skip(4) + body(0) = 7
    assert math.isclose(result.points_earned, 7.0)


def test_multi_page_averages_subscores() -> None:
    perfect = make_page(
        headings=[Heading(level=1, text="A"), Heading(level=2, text="B")],
        markdown="Body " * 50,
    )
    no_h1 = make_page(
        headings=[Heading(level=2, text="A")],
        markdown="Body " * 50,
    )
    result = semantic.check(make_crawl(pages=[perfect, no_h1]))
    # perfect: 10, no_h1: 7 → avg 8.5
    assert math.isclose(result.points_earned, 8.5)


def test_low_score_lands_in_fail_band() -> None:
    """No H1, heading skip, empty body -> 0 pts/page -> fail."""
    headings = [Heading(level=2, text="Service"), Heading(level=4, text="Skip!")]
    page = make_page(headings=headings, markdown="")
    result = semantic.check(make_crawl(pages=[page]))
    assert math.isclose(result.points_earned, 0.0)
    assert result.status == "fail"


def test_constants_match_checker_module() -> None:
    assert semantic.CHECKER_ID == "semantic"
    assert semantic.POINTS_POSSIBLE == 10.0
