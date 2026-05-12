"""FileFetcher handles auxiliary text files (robots.txt, llms.txt, etc.).

The audit checkers consume `CrawlResult.robots_txt_content`, etc. Those fields
are populated by `crawl_site` calling `fetcher.fetch(aux_url, render=False)`.

For tests, the FileFetcher must serve auxiliary files from the same fixture
directory it serves index.html from.
"""

from __future__ import annotations

from pathlib import Path

from aeo.crawl.ingest import FileFetcher

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sites"


async def test_filefetcher_serves_robots_txt_from_fixture_dir() -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    raw = await fetcher.fetch("https://wordpress.example/robots.txt", render=False)
    assert raw is not None
    assert raw.status_code == 200
    assert "User-agent" in raw.html
    assert "Sitemap" in raw.html


async def test_filefetcher_serves_sitemap_from_fixture_dir() -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    raw = await fetcher.fetch("https://wordpress.example/sitemap.xml", render=False)
    assert raw is not None
    assert raw.status_code == 200
    assert "<urlset" in raw.html


async def test_filefetcher_aux_missing_returns_404() -> None:
    """An aux URL whose file is absent in the fixture dir → status 404 (not None).

    Returning 404 lets crawl_site distinguish 'no file' from 'fetcher refused'.
    """
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    raw = await fetcher.fetch("https://wordpress.example/llms.txt", render=False)
    assert raw is not None
    assert raw.status_code == 404
    assert raw.html == ""


async def test_filefetcher_unmapped_aux_returns_none() -> None:
    """A URL on an unknown domain → None (fetcher genuinely doesn't know it)."""
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    raw = await fetcher.fetch("https://other.example/robots.txt", render=False)
    assert raw is None
