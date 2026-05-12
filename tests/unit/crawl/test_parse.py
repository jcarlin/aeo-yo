"""HTML page parsing into PageSnapshot (`aeo.crawl.parse`).

Per PRD §8.1: extract title, meta tags, headings hierarchy, canonical,
internal/external links, images+alt, JSON-LD blocks, microdata, Open Graph.
"""

from __future__ import annotations

from pathlib import Path

from aeo.crawl import parse

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sites"


def test_parse_extracts_title_meta_canonical() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=42,
        rendered=True,
    )
    assert page.title is not None
    assert "Denver Drain Pros" in page.title
    assert page.canonical_url == "https://denverdrains.example/"
    assert "description" in page.meta
    assert "Family-owned plumbers" in page.meta["description"]


def test_parse_extracts_headings_with_levels() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    levels = [h.level for h in page.headings]
    assert 1 in levels
    assert 2 in levels
    h1s = [h for h in page.headings if h.level == 1]
    assert any(h.text == "Denver Drain Pros" for h in h1s)


def test_parse_classifies_links_internal_vs_external() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    assert any("denverdrains.example/services" in u for u in page.links_internal)
    assert any("facebook.com" in u for u in page.links_external)
    # tel: and mailto: must not appear in either link bucket.
    for url in page.links_internal + page.links_external:
        assert not url.startswith("tel:")
        assert not url.startswith("mailto:")


def test_parse_extracts_jsonld_blocks() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    assert page.json_ld
    block = page.json_ld[0]
    assert block.get("@type") == "Plumber"
    assert block["address"]["streetAddress"] == "1820 Welton St"


def test_parse_extracts_open_graph() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    assert page.open_graph.get("title") == "Denver Drain Pros"
    assert page.open_graph.get("type") == "website"


def test_parse_extracts_images_with_alt() -> None:
    html = """<html><body>
      <img src="/a.jpg" alt="A">
      <img src="https://cdn.example/b.png">
      <img src="c.gif" alt="">
    </body></html>"""
    page = parse.parse_page(
        url="https://x.example/",
        html=html,
        base_domain="x.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    srcs = [img.src for img in page.images]
    assert "/a.jpg" in srcs
    assert "https://cdn.example/b.png" in srcs
    a = next(img for img in page.images if img.src == "/a.jpg")
    assert a.alt == "A"


def test_parse_token_count_present() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    page = parse.parse_page(
        url="https://denverdrains.example/",
        html=html,
        base_domain="denverdrains.example",
        html_path=Path("/tmp/x.html"),
        status_code=200,
        fetch_duration_ms=0,
        rendered=True,
    )
    assert page.token_count > 0
