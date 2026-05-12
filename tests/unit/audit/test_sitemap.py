"""Audit checker: sitemap.xml (5 pts).

Scoring (sums to 5):
    3 — sitemap.xml present at the site root
    1 — parses as valid XML (at minimum, a `<urlset>` or `<sitemapindex>` root)
    1 — referenced from robots.txt via a `Sitemap:` directive
"""

from __future__ import annotations

from aeo.audit.checkers import sitemap

from .conftest import make_crawl


def test_missing_sitemap_fails() -> None:
    result = sitemap.check(make_crawl(sitemap_xml_content=None))
    assert result.checker_id == "sitemap"
    assert result.points_possible == 5.0
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_invalid_sitemap_only_exists() -> None:
    # Present but not a valid urlset.
    result = sitemap.check(make_crawl(sitemap_xml_content="<html>nope</html>"))
    assert result.points_earned == 3.0
    assert result.status == "warn"
    assert any("xml" in f.message.lower() or "invalid" in f.message.lower() for f in result.findings)


def test_garbage_sitemap_unparseable_only_exists() -> None:
    result = sitemap.check(make_crawl(sitemap_xml_content="<<not xml at all"))
    assert result.points_earned == 3.0
    assert result.status == "warn"


def test_valid_sitemap_without_robots_reference() -> None:
    content = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://example.com/</loc></url>
</urlset>"""
    result = sitemap.check(
        make_crawl(sitemap_xml_content=content, robots_txt_content="User-agent: *\nDisallow:\n")
    )
    assert result.points_earned == 4.0
    assert result.status == "warn"
    assert any("robots" in f.message.lower() for f in result.findings)


def test_valid_sitemapindex_counts_as_valid() -> None:
    content = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://example.com/sitemap1.xml</loc></sitemap>
</sitemapindex>"""
    result = sitemap.check(make_crawl(sitemap_xml_content=content))
    assert result.points_earned == 4.0


def test_perfect_sitemap_with_robots_ref() -> None:
    content = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://example.com/</loc></url>
</urlset>"""
    robots = "User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml\n"
    result = sitemap.check(
        make_crawl(sitemap_xml_content=content, robots_txt_content=robots)
    )
    assert result.points_earned == 5.0
    assert result.status == "pass"


def test_constants_match_checker_module() -> None:
    assert sitemap.CHECKER_ID == "sitemap"
    assert sitemap.POINTS_POSSIBLE == 5.0
