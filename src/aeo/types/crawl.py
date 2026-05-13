"""Crawl result types."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aeo.crawl.antibot import AntiBotBlock
from aeo.types.business import BusinessFacts


class Heading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: int = Field(ge=1, le=6)
    text: str


class ImageRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    src: str
    alt: str | None = None


class PageSnapshot(BaseModel):
    """One fetched page within a crawl."""

    model_config = ConfigDict(extra="forbid")

    url: str
    canonical_url: str | None = None
    title: str | None = None
    meta: dict[str, str] = Field(default_factory=dict)
    headings: list[Heading] = Field(default_factory=list)
    links_internal: list[str] = Field(default_factory=list)
    links_external: list[str] = Field(default_factory=list)
    images: list[ImageRef] = Field(default_factory=list)
    json_ld: list[dict[str, Any]] = Field(default_factory=list)
    microdata: list[dict[str, Any]] = Field(default_factory=list)
    open_graph: dict[str, str] = Field(default_factory=dict)
    status_code: int
    fetch_duration_ms: int
    rendered: bool  # True if Playwright-rendered, False if HTTP-only
    html_path: Path  # Disk snapshot location
    markdown: str | None = None
    token_count: int = 0


class AuxFile(BaseModel):
    """Auxiliary HTTP resource fetched alongside the crawl (robots.txt, well-known/*, etc.).

    Wraps body + status + headers so header-aware checkers (markdown_negotiation,
    future Web Bot Auth header inspection) have everything they need on the
    CrawlResult without extra fetches. Body-only consumers reach `.body`.
    """

    model_config = ConfigDict(extra="forbid")

    body: str
    status_code: int
    headers: dict[str, str] = Field(default_factory=dict)


class MarkdownProbe(BaseModel):
    """Result of a single `GET /` with `Accept: text/markdown`.

    Drives the `markdown_negotiation` audit checker. Stored on CrawlResult
    rather than fetched at check-time so the checker stays sync (per the
    existing checker pattern).
    """

    model_config = ConfigDict(extra="forbid")

    status_code: int
    content_type: str
    body_starts_with_markdown_signal: bool
    vary_accept: bool


class CrawlResult(BaseModel):
    """Output of crawl/runner. Persisted via persist/snapshots + DB row."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    domain: str
    pages: list[PageSnapshot] = Field(default_factory=list)
    no_js_pages: dict[str, PageSnapshot] = Field(default_factory=dict)
    business_facts: BusinessFacts = Field(default_factory=BusinessFacts)
    snapshot_dir: Path
    crawl_duration_ms: int
    pages_attempted: int
    pages_succeeded: int
    started_at: AwareDatetime
    completed_at: AwareDatetime
    robots_txt_content: str | None = None  # raw, for audit consumption
    llms_txt_content: str | None = None
    agents_md_content: str | None = None
    sitemap_xml_content: str | None = None
    agent_permissions_content: str | None = None
    platform_id: str | None = None
    antibot_block: AntiBotBlock | None = None
    # iAR-parity probes (Part A of docs/IAR-PARITY-HYBRID-PLAN.md). All None
    # when the crawl didn't observe them; checkers handle the None case.
    markdown_negotiation: MarkdownProbe | None = None
    web_bot_auth_directory_content: str | None = None
    mcp_server_card_content: str | None = None
    agent_skills_index_content: str | None = None
