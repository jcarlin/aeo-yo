"""Pure HTML → PageSnapshot extraction.

PRD §8.1 per-page extraction targets:
    title, meta tags, headings hierarchy, canonical, internal/external links,
    images+alt, JSON-LD blocks, microdata, Open Graph.

This is a pure function over (url, html) → PageSnapshot. No I/O.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import tiktoken
from bs4 import BeautifulSoup, Tag

from aeo.types.crawl import Heading, ImageRef, PageSnapshot

_ENCODER = tiktoken.get_encoding("cl100k_base")
_LINK_SKIP_SCHEMES = ("tel:", "mailto:", "javascript:")


def parse_page(
    *,
    url: str,
    html: str,
    base_domain: str,
    html_path: Path,
    status_code: int,
    fetch_duration_ms: int,
    rendered: bool,
) -> PageSnapshot:
    """Extract a structured PageSnapshot from raw HTML."""
    soup = BeautifulSoup(html, "lxml")

    title = _first_text(soup.find("title"))

    canonical_tag = soup.find("link", rel=lambda v: bool(v and "canonical" in v))
    canonical_url: str | None = None
    if isinstance(canonical_tag, Tag):
        href = canonical_tag.get("href")
        if isinstance(href, str):
            canonical_url = href

    meta = _extract_meta(soup)
    open_graph = _extract_open_graph(soup)
    headings = _extract_headings(soup)
    links_internal, links_external = _extract_links(soup, url=url, base_domain=base_domain)
    images = _extract_images(soup)
    json_ld = _extract_jsonld(soup)
    microdata = _extract_microdata(soup)
    text = _visible_text(soup)
    token_count = len(_ENCODER.encode(text))

    return PageSnapshot(
        url=url,
        canonical_url=canonical_url,
        title=title,
        meta=meta,
        headings=headings,
        links_internal=links_internal,
        links_external=links_external,
        images=images,
        json_ld=json_ld,
        microdata=microdata,
        open_graph=open_graph,
        status_code=status_code,
        fetch_duration_ms=fetch_duration_ms,
        rendered=rendered,
        html_path=html_path,
        markdown=text,
        token_count=token_count,
    )


def _first_text(node: Tag | None) -> str | None:
    if node is None:
        return None
    text = node.get_text(strip=True)
    return text or None


def _extract_meta(soup: BeautifulSoup) -> dict[str, str]:
    out: dict[str, str] = {}
    for tag in soup.find_all("meta"):
        if not isinstance(tag, Tag):
            continue
        name = tag.get("name")
        if isinstance(name, str):
            content = tag.get("content")
            if isinstance(content, str):
                out[name.lower()] = content
    return out


def _extract_open_graph(soup: BeautifulSoup) -> dict[str, str]:
    out: dict[str, str] = {}
    for tag in soup.find_all("meta"):
        if not isinstance(tag, Tag):
            continue
        prop = tag.get("property")
        if isinstance(prop, str) and prop.startswith("og:"):
            content = tag.get("content")
            if isinstance(content, str):
                out[prop[3:]] = content
    return out


def _extract_headings(soup: BeautifulSoup) -> list[Heading]:
    headings: list[Heading] = []
    for level in range(1, 7):
        for tag in soup.find_all(f"h{level}"):
            text = tag.get_text(strip=True)
            if text:
                headings.append(Heading(level=level, text=text))
    return headings


def _extract_links(
    soup: BeautifulSoup, *, url: str, base_domain: str
) -> tuple[list[str], list[str]]:
    internal: list[str] = []
    external: list[str] = []
    seen: set[str] = set()
    for tag in soup.find_all("a"):
        if not isinstance(tag, Tag):
            continue
        href = tag.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        if href.lower().startswith(_LINK_SKIP_SCHEMES):
            continue
        absolute = urljoin(url, href)
        if absolute in seen:
            continue
        seen.add(absolute)
        host = urlparse(absolute).netloc.lower()
        if host == "" or base_domain.lower() in host:
            internal.append(absolute)
        else:
            external.append(absolute)
    return internal, external


def _extract_images(soup: BeautifulSoup) -> list[ImageRef]:
    out: list[ImageRef] = []
    for tag in soup.find_all("img"):
        if not isinstance(tag, Tag):
            continue
        src = tag.get("src")
        if not isinstance(src, str) or not src.strip():
            continue
        alt = tag.get("alt")
        out.append(ImageRef(src=src, alt=alt if isinstance(alt, str) else None))
    return out


def _extract_jsonld(soup: BeautifulSoup) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        if not isinstance(tag, Tag) or not tag.string:
            continue
        try:
            data = json.loads(tag.string)
        except json.JSONDecodeError:
            continue
        for entry in _flatten(data):
            if isinstance(entry, dict):
                out.append(entry)
    return out


def _flatten(data: Any) -> list[Any]:
    if isinstance(data, list):
        return [item for sub in data for item in _flatten(sub)]
    if isinstance(data, dict):
        graph = data.get("@graph")
        if isinstance(graph, list):
            return [item for sub in graph for item in _flatten(sub)]
        return [data]
    return []


def _extract_microdata(soup: BeautifulSoup) -> list[dict[str, Any]]:
    """Best-effort microdata: top-level itemscope nodes with itemtype."""
    out: list[dict[str, Any]] = []
    for tag in soup.find_all(attrs={"itemscope": True}):
        if not isinstance(tag, Tag):
            continue
        item_type = tag.get("itemtype")
        if not isinstance(item_type, str):
            continue
        props: dict[str, str] = {}
        for prop_tag in tag.find_all(attrs={"itemprop": True}):
            if not isinstance(prop_tag, Tag):
                continue
            name = prop_tag.get("itemprop")
            if not isinstance(name, str):
                continue
            value = prop_tag.get("content") or prop_tag.get_text(strip=True)
            if isinstance(value, str):
                props[name] = value
        out.append({"itemtype": item_type, "properties": props})
    return out


def _visible_text(soup: BeautifulSoup) -> str:
    for unwanted in soup(["script", "style", "noscript"]):
        unwanted.decompose()
    return soup.get_text(" ", strip=True)
