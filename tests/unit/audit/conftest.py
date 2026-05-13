"""Shared helpers for audit unit tests.

Audit checkers consume `CrawlResult`. These factories produce minimal valid
CrawlResults so tests can focus on the inputs each checker actually reads
(e.g., robots.txt content, JSON-LD blocks, render-mode diff sizes).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aeo.types.business import BusinessFacts
from aeo.types.crawl import CrawlResult, Heading, MarkdownProbe, PageSnapshot

_MISSING: Any = object()


def make_page(
    *,
    url: str = "https://example.com/",
    title: str | None = "Example",
    headings: Any = _MISSING,
    json_ld: list[dict[str, Any]] | None = None,
    markdown: Any = _MISSING,
    token_count: int = 1000,
    rendered: bool = True,
    html_path: Path | None = None,
) -> PageSnapshot:
    if headings is _MISSING:
        headings = [Heading(level=1, text=title or "")]
    if markdown is _MISSING:
        markdown = title or ""
    return PageSnapshot(
        url=url,
        title=title,
        headings=headings,
        json_ld=json_ld or [],
        markdown=markdown,
        token_count=token_count,
        status_code=200,
        fetch_duration_ms=1,
        rendered=rendered,
        html_path=html_path or Path("/tmp/nonexistent.html"),
    )


def make_crawl(
    *,
    run_id: str = "test-run",
    domain: str = "example.com",
    pages: Any = _MISSING,
    no_js_pages: dict[str, PageSnapshot] | None = None,
    business_facts: BusinessFacts | None = None,
    robots_txt_content: str | None = None,
    llms_txt_content: str | None = None,
    agents_md_content: str | None = None,
    sitemap_xml_content: str | None = None,
    agent_permissions_content: str | None = None,
    platform_id: str | None = "raw_html",
    markdown_negotiation: MarkdownProbe | None = None,
    web_bot_auth_directory_content: str | None = None,
    mcp_server_card_content: str | None = None,
    agent_skills_index_content: str | None = None,
) -> CrawlResult:
    if pages is _MISSING:
        pages = [make_page()]
    now = datetime.now(UTC)
    return CrawlResult(
        run_id=run_id,
        domain=domain,
        pages=pages,
        no_js_pages=no_js_pages or {},
        business_facts=business_facts or BusinessFacts(),
        snapshot_dir=Path("/tmp/snapshot"),
        crawl_duration_ms=10,
        pages_attempted=len(pages),
        pages_succeeded=len(pages),
        started_at=now,
        completed_at=now,
        robots_txt_content=robots_txt_content,
        llms_txt_content=llms_txt_content,
        agents_md_content=agents_md_content,
        sitemap_xml_content=sitemap_xml_content,
        agent_permissions_content=agent_permissions_content,
        platform_id=platform_id,
        markdown_negotiation=markdown_negotiation,
        web_bot_auth_directory_content=web_bot_auth_directory_content,
        mcp_server_card_content=mcp_server_card_content,
        agent_skills_index_content=agent_skills_index_content,
    )
