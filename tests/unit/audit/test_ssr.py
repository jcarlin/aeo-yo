"""Audit checker: server-side render coverage (15 pts).

Agents typically don't render JS. If a page's content only materializes after
JS, agents see nothing. We compare each crawled page's rendered markdown size
to its no-JS markdown size — the ratio measures SSR coverage.

Scoring:
    score = average(min(no_js / rendered, 1.0)) * 15.0

Edge cases:
    - rendered markdown empty → ratio defined as 0
    - no no_js counterpart → ratio for that page is 0 (assume worst case)
    - antibot-blocked crawls have zero pages → return 0 with a clear finding
"""

from __future__ import annotations

import math

from aeo.audit.checkers import ssr

from .conftest import make_crawl, make_page


def test_no_pages_fails_with_finding() -> None:
    crawl = make_crawl(pages=[])
    result = ssr.check(crawl)
    assert result.checker_id == "ssr"
    assert result.points_possible == 15.0
    assert result.points_earned == 0.0
    assert result.status == "fail"
    assert result.findings


def test_raw_html_full_score() -> None:
    """Same content rendered vs no-JS → full SSR coverage."""
    rendered = make_page(url="https://x.com/", markdown="A" * 1000)
    no_js = make_page(url="https://x.com/", markdown="A" * 1000, rendered=False)
    crawl = make_crawl(pages=[rendered], no_js_pages={"https://x.com/": no_js})
    result = ssr.check(crawl)
    assert math.isclose(result.points_earned, 15.0)
    assert result.status == "pass"


def test_pure_spa_zero_score() -> None:
    """JS-rendered SPA: no-JS markdown empty → zero ratio."""
    rendered = make_page(url="https://x.com/", markdown="A" * 1000)
    no_js = make_page(url="https://x.com/", markdown="", rendered=False)
    crawl = make_crawl(pages=[rendered], no_js_pages={"https://x.com/": no_js})
    result = ssr.check(crawl)
    assert math.isclose(result.points_earned, 0.0)
    assert result.status == "fail"
    assert any(
        "javascript" in f.message.lower() or "js" in f.message.lower() for f in result.findings
    )


def test_partial_ssr_half_score() -> None:
    """50% of content is in the SSR HTML, 50% loaded by JS."""
    rendered = make_page(url="https://x.com/", markdown="A" * 1000)
    no_js = make_page(url="https://x.com/", markdown="A" * 500, rendered=False)
    crawl = make_crawl(pages=[rendered], no_js_pages={"https://x.com/": no_js})
    result = ssr.check(crawl)
    assert math.isclose(result.points_earned, 7.5)


def test_missing_no_js_counterpart_treated_as_zero() -> None:
    rendered = make_page(url="https://x.com/", markdown="A" * 1000)
    # no_js_pages absent for this URL
    crawl = make_crawl(pages=[rendered], no_js_pages={})
    result = ssr.check(crawl)
    assert math.isclose(result.points_earned, 0.0)


def test_multi_page_averages() -> None:
    page1 = make_page(url="https://x.com/a", markdown="A" * 1000)
    page2 = make_page(url="https://x.com/b", markdown="A" * 1000)
    no_js1 = make_page(url="https://x.com/a", markdown="A" * 1000, rendered=False)
    no_js2 = make_page(url="https://x.com/b", markdown="A" * 500, rendered=False)
    crawl = make_crawl(
        pages=[page1, page2],
        no_js_pages={"https://x.com/a": no_js1, "https://x.com/b": no_js2},
    )
    result = ssr.check(crawl)
    # (1.0 + 0.5) / 2 = 0.75 → 11.25
    assert math.isclose(result.points_earned, 11.25)


def test_rendered_markdown_empty_treated_as_zero() -> None:
    rendered = make_page(url="https://x.com/", markdown="")
    no_js = make_page(url="https://x.com/", markdown="", rendered=False)
    crawl = make_crawl(pages=[rendered], no_js_pages={"https://x.com/": no_js})
    result = ssr.check(crawl)
    assert math.isclose(result.points_earned, 0.0)


def test_constants_match_checker_module() -> None:
    assert ssr.CHECKER_ID == "ssr"
    assert ssr.POINTS_POSSIBLE == 15.0
