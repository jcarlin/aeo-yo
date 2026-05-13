"""Crawl orchestrator.

Coordinates: fetch (via injected `Fetcher`) → platform-detect → antibot →
parse → ground-truth → snapshot. The fetcher abstraction lets production
swap between Crawl4AI/Playwright (rendered) + httpx (no-JS) while tests use
a deterministic FileFetcher reading from `tests/fixtures/sites/`.

Per Open Decision #5: an unregistered platform refuses with
UnregisteredPlatformError rather than silently degrading.
"""

from __future__ import annotations

import json
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, ConfigDict, Field

from aeo.crawl import ground_truth, parse, snapshot
from aeo.crawl.antibot import detect_antibot
from aeo.crawl.platforms import detect_platform, load_profiles, read_generator
from aeo.crawl.politeness import RateLimiter, host_for, user_agent
from aeo.observe.logging import get_logger
from aeo.paths import run_crawl_dir
from aeo.types.business import BusinessFacts
from aeo.types.crawl import AuxFile, CrawlResult, MarkdownProbe, PageSnapshot

log = get_logger(__name__)


class RawFetch(BaseModel):
    """The raw response from a fetcher."""

    model_config = ConfigDict(extra="forbid")

    url: str
    html: str
    status_code: int
    rendered: bool
    fetch_duration_ms: int = 0
    headers: dict[str, str] = Field(default_factory=dict)


@runtime_checkable
class Fetcher(Protocol):
    """Anything that can fetch a URL with or without JS rendering.

    `@runtime_checkable` so that Pydantic models embedding Fetcher fields
    (e.g. `ProductionFetcher`) can validate via isinstance.

    `request_headers` (added for iAR-parity work) is optional — markdown
    negotiation passes `Accept: text/markdown`; everything else leaves it None.
    """

    async def fetch(
        self,
        url: str,
        *,
        render: bool,
        request_headers: dict[str, str] | None = None,
    ) -> RawFetch | None: ...


# Auxiliary file registry: each entry is (logical_key, candidate_paths).
# The first candidate path to return HTTP 200 wins. Single-element tuples
# preserve the original Phase 1 behavior; multi-element ones support the
# spec drift seen in the wild for iAR-parity well-known probes (the MCP and
# Agent Skills specs have legacy + current path variants).
_AUX_FILE_REGISTRY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("robots.txt", ("robots.txt",)),
    ("llms.txt", ("llms.txt",)),
    ("AGENTS.md", ("AGENTS.md",)),
    ("CLAUDE.md", ("CLAUDE.md",)),
    ("sitemap.xml", ("sitemap.xml",)),
    ("agent-permissions.json", ("agent-permissions.json",)),
    # iAR-parity well-known probes.
    ("web_bot_auth", (".well-known/http-message-signatures-directory",)),
    (
        "mcp_server_card",
        (
            ".well-known/mcp/server-card.json",
            ".well-known/mcp/server-cards.json",
            ".well-known/mcp.json",
        ),
    ),
    (
        "agent_skills_index",
        (".well-known/agent-skills/index.json", ".well-known/skills/index.json"),
    ),
)

# Flat union of every candidate path the registry might fetch. Drives
# `FileFetcher`'s aux-file allowlist; production fetchers don't use it.
AUX_FILE_BASENAMES: tuple[str, ...] = tuple(
    path for _, paths in _AUX_FILE_REGISTRY for path in paths
)


class FileFetcher(BaseModel):
    """Deterministic in-test fetcher reading HTML from fixture dirs.

    Also serves auxiliary text files (robots.txt, llms.txt, AGENTS.md,
    sitemap.xml, agent-permissions.json) from the same fixture directory
    when their URL path matches a known aux basename.
    """

    model_config = ConfigDict(extra="forbid")

    url_to_fixture_dir: dict[str, Path]

    async def fetch(
        self,
        url: str,
        *,
        render: bool,
        request_headers: dict[str, str] | None = None,
    ) -> RawFetch | None:
        # FileFetcher is deterministic; request_headers is accepted for
        # Protocol compatibility but doesn't change fixture lookup.
        _ = request_headers
        fixture_dir = self.url_to_fixture_dir.get(url)
        if fixture_dir is not None:
            path = fixture_dir / ("index.html" if render else "index.no_js.html")
            if not path.exists():
                path = fixture_dir / "index.html"
            if not path.exists():
                return None
            return RawFetch(
                url=url,
                html=path.read_text(encoding="utf-8"),
                status_code=200,
                rendered=render,
                fetch_duration_ms=1,
                headers={"Server": "FileFetcher"},
            )
        # Aux file lookup: strip the trailing aux basename and re-check the dict.
        parsed = urlparse(url)
        basename = parsed.path.lstrip("/")
        if basename in AUX_FILE_BASENAMES:
            base_url = f"{parsed.scheme}://{parsed.netloc}/"
            aux_dir = self.url_to_fixture_dir.get(base_url)
            if aux_dir is None:
                return None
            aux_path = aux_dir / basename
            if aux_path.exists():
                return RawFetch(
                    url=url,
                    html=aux_path.read_text(encoding="utf-8"),
                    status_code=200,
                    rendered=False,
                    fetch_duration_ms=1,
                    headers={"Server": "FileFetcher"},
                )
            return RawFetch(
                url=url,
                html="",
                status_code=404,
                rendered=False,
                fetch_duration_ms=1,
                headers={"Server": "FileFetcher"},
            )
        return None


async def crawl_site(
    *,
    url: str,
    run_id: str,
    fetcher: Fetcher,
    max_depth: int = 3,
    max_pages: int = 500,
    rate_limiter: RateLimiter | None = None,
) -> CrawlResult:
    """Crawl `url` and return a fully-populated CrawlResult.

    On Cloudflare/antibot challenge: returns a CrawlResult with
    `antibot_block` populated and zero pages — the audit checker handles it
    as a finding rather than a crash (Risk R1 mitigation).
    """
    started_at = datetime.now(UTC)
    domain = urlparse(url).netloc
    crawl_dir = run_crawl_dir(run_id, domain)
    limiter = rate_limiter or RateLimiter.from_settings()

    # 1. Root fetch (rendered).
    await limiter.acquire(host_for(url))
    root = await fetcher.fetch(url, render=True)
    if root is None:
        raise RuntimeError(f"Fetcher returned no response for root URL {url!r}")

    # 2. Antibot check on root response.
    block = detect_antibot(html=root.html, status_code=root.status_code, headers=root.headers)
    if block is not None:
        log.warning("antibot_block_detected", url=url, platform=block.platform)
        completed_at = datetime.now(UTC)
        return CrawlResult(
            run_id=run_id,
            domain=domain,
            pages=[],
            no_js_pages={},
            business_facts=BusinessFacts(),
            snapshot_dir=crawl_dir,
            crawl_duration_ms=int((completed_at - started_at).total_seconds() * 1000),
            pages_attempted=1,
            pages_succeeded=0,
            started_at=started_at,
            completed_at=completed_at,
            antibot_block=block,
        )

    # 3. Platform detection — never raises; falls back to `raw_html` when
    # nothing matches. When we fall back AND the page advertises a CMS via
    # `<meta name="generator">`, dump the evidence: that's a candidate for
    # a future profile addition.
    platform_id = detect_platform(html=root.html, headers=root.headers, url=url)
    if platform_id == "raw_html":
        generator = read_generator(root.html)
        if generator:
            _dump_no_fingerprint_evidence(crawl_dir=crawl_dir, raw=root, generator=generator)
    profile = load_profiles()[platform_id]

    # 4. BFS over discovered internal links.
    rendered_pages: list[PageSnapshot] = []
    no_js_pages: dict[str, PageSnapshot] = {}
    seen: set[str] = {url}
    queue: deque[tuple[RawFetch, int]] = deque([(root, 0)])
    pages_attempted = 0

    while queue and len(rendered_pages) < max_pages:
        raw, depth = queue.popleft()
        pages_attempted += 1
        page = await _persist_and_parse(raw=raw, crawl_dir=crawl_dir, domain=domain)
        rendered_pages.append(page)

        # Always also fetch no-JS for render-mode diff.
        await limiter.acquire(host_for(raw.url))
        no_js_raw = await fetcher.fetch(raw.url, render=False)
        if no_js_raw is not None:
            no_js_page = await _persist_and_parse(
                raw=no_js_raw, crawl_dir=crawl_dir, domain=domain, variant="no_js"
            )
            no_js_pages[raw.url] = no_js_page

        if depth < max_depth:
            for link in page.links_internal:
                absolute = urljoin(raw.url, link)
                if absolute in seen:
                    continue
                seen.add(absolute)
                if len(seen) > max_pages:
                    break
                await limiter.acquire(host_for(absolute))
                child = await fetcher.fetch(absolute, render=True)
                if child is not None:
                    queue.append((child, depth + 1))

    # 5. Ground truth from the rendered root page (profile-driven).
    facts = ground_truth.extract_business_facts(html=root.html, profile=profile)

    # 6. Auxiliary files (robots.txt, llms.txt, well-known/*, etc.) +
    #    Markdown negotiation probe.
    aux = await _fetch_auxiliary_files(fetcher=fetcher, base_url=url, limiter=limiter)
    md_probe = await _probe_markdown_negotiation(
        fetcher=fetcher, base_url=url, limiter=limiter
    )

    completed_at = datetime.now(UTC)
    log.info(
        "crawl_completed",
        run_id=run_id,
        domain=domain,
        platform=platform_id,
        pages_succeeded=len(rendered_pages),
        ua=user_agent(),
    )
    return CrawlResult(
        run_id=run_id,
        domain=domain,
        pages=rendered_pages,
        no_js_pages=no_js_pages,
        business_facts=facts,
        snapshot_dir=crawl_dir,
        crawl_duration_ms=int((completed_at - started_at).total_seconds() * 1000),
        pages_attempted=pages_attempted,
        pages_succeeded=len(rendered_pages),
        started_at=started_at,
        completed_at=completed_at,
        platform_id=platform_id,
        robots_txt_content=_body_or_none(aux.get("robots.txt")),
        llms_txt_content=_body_or_none(aux.get("llms.txt")),
        agents_md_content=(
            _body_or_none(aux.get("AGENTS.md")) or _body_or_none(aux.get("CLAUDE.md"))
        ),
        sitemap_xml_content=_body_or_none(aux.get("sitemap.xml")),
        agent_permissions_content=_body_or_none(aux.get("agent-permissions.json")),
        markdown_negotiation=md_probe,
        web_bot_auth_directory_content=_body_or_none(aux.get("web_bot_auth")),
        mcp_server_card_content=_body_or_none(aux.get("mcp_server_card")),
        agent_skills_index_content=_body_or_none(aux.get("agent_skills_index")),
    )


def _body_or_none(aux: AuxFile | None) -> str | None:
    """Bridge `AuxFile | None` to the legacy `str | None` audit-consumed fields."""
    return aux.body if aux is not None else None


async def _fetch_auxiliary_files(
    *,
    fetcher: Fetcher,
    base_url: str,
    limiter: RateLimiter,
) -> dict[str, AuxFile | None]:
    """Fetch every aux file in the registry, with candidate-path fallback.

    For each (logical_key, candidate_paths) entry: try each path in order,
    stopping at the first HTTP-200 response with a non-empty body. Returns a
    dict keyed by logical_key; missing entries (every candidate 404 or empty)
    map to None.

    Returns `AuxFile` (body + status + headers) so header-aware checkers can
    inspect the response without re-fetching.
    """
    aux: dict[str, AuxFile | None] = {}
    for key, candidates in _AUX_FILE_REGISTRY:
        aux[key] = await _fetch_first_available(
            fetcher=fetcher, base_url=base_url, candidates=candidates, limiter=limiter
        )
    return aux


async def _fetch_first_available(
    *,
    fetcher: Fetcher,
    base_url: str,
    candidates: tuple[str, ...],
    limiter: RateLimiter,
) -> AuxFile | None:
    for candidate in candidates:
        aux_url = urljoin(base_url, candidate)
        await limiter.acquire(host_for(aux_url))
        raw = await fetcher.fetch(aux_url, render=False)
        if raw is None or raw.status_code >= 400 or not raw.html.strip():
            continue
        return AuxFile(body=raw.html, status_code=raw.status_code, headers=raw.headers)
    return None


_MARKDOWN_HEAD_HINTS = ("#", "---", "* ", "- ", "[")


async def _probe_markdown_negotiation(
    *,
    fetcher: Fetcher,
    base_url: str,
    limiter: RateLimiter,
) -> MarkdownProbe | None:
    """Issue a single `GET /` with `Accept: text/markdown` and classify the response.

    Returns None on fetch failure; the audit checker treats that as a soft-warn
    "no probe" outcome.
    """
    await limiter.acquire(host_for(base_url))
    raw = await fetcher.fetch(
        base_url, render=False, request_headers={"Accept": "text/markdown"}
    )
    if raw is None:
        return None
    headers_lower = {k.lower(): v for k, v in raw.headers.items()}
    content_type = headers_lower.get("content-type", "")
    vary = headers_lower.get("vary", "")
    vary_accept = "accept" in vary.lower()
    body_stripped = raw.html.lstrip()
    markdown_signal = content_type.lower().startswith("text/markdown") or (
        body_stripped.startswith(_MARKDOWN_HEAD_HINTS) and "<html" not in raw.html[:1024].lower()
    )
    return MarkdownProbe(
        status_code=raw.status_code,
        content_type=content_type,
        body_starts_with_markdown_signal=markdown_signal,
        vary_accept=vary_accept,
    )


def _dump_no_fingerprint_evidence(
    *,
    crawl_dir: Path,
    raw: RawFetch,
    generator: str,
) -> None:
    """Write the root HTML + headers to disk so we can grow the profile registry."""
    crawl_dir.mkdir(parents=True, exist_ok=True)
    (crawl_dir / "_no_fingerprint_dump.html").write_text(
        raw.html[:16384], encoding="utf-8"
    )
    (crawl_dir / "_no_fingerprint_dump.json").write_text(
        json.dumps(
            {
                "url": raw.url,
                "status_code": raw.status_code,
                "rendered": raw.rendered,
                "html_length": len(raw.html),
                "headers": raw.headers,
                "detected_generator": generator,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    log.warning(
        "crawl_no_platform_fingerprint",
        crawl_dir=str(crawl_dir),
        url=raw.url,
        generator=generator,
        html_length=len(raw.html),
    )


async def _persist_and_parse(
    *,
    raw: RawFetch,
    crawl_dir: Path,
    domain: str,
    variant: str = "rendered",
) -> PageSnapshot:
    """Write raw HTML+meta to disk and return a parsed PageSnapshot."""
    sub_dir = crawl_dir if variant == "rendered" else crawl_dir / "no_js"
    html_path, _meta_path = snapshot.write_page_blob(
        crawl_dir=sub_dir,
        url=raw.url,
        html=raw.html,
        meta={
            "status_code": raw.status_code,
            "fetch_duration_ms": raw.fetch_duration_ms,
            "rendered": raw.rendered,
            "headers": raw.headers,
        },
    )
    return parse.parse_page(
        url=raw.url,
        html=raw.html,
        base_domain=domain,
        html_path=html_path,
        status_code=raw.status_code,
        fetch_duration_ms=raw.fetch_duration_ms,
        rendered=raw.rendered,
    )


__all__ = [
    "Fetcher",
    "FileFetcher",
    "RawFetch",
    "crawl_site",
]
