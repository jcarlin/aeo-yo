"""Production fetchers used by `aeo crawl`.

Three implementations:
    - `HttpxFetcher` — pure HTTP, no JS render. Cheap; used for the no-JS
      arm of the render-mode pair.
    - `Crawl4AIFetcher` — Playwright-driven render via Crawl4AI. Used for
      the rendered arm.
    - `ProductionFetcher` — composes both, dispatching by the `render` flag.

Tests use `crawl.ingest.FileFetcher` instead of these. Live smoke (manual
gate) is what exercises these in anger.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from aeo.crawl.ingest import Fetcher, RawFetch
from aeo.crawl.politeness import user_agent
from aeo.observe.logging import get_logger
from aeo.utils import http as http_utils

log = get_logger(__name__)


@dataclass(slots=True)
class HttpxFetcher:
    """Pure-HTTP fetcher (no JS). Backed by the shared async httpx client."""

    timeout_seconds: float = 30.0

    async def fetch(self, url: str, *, render: bool) -> RawFetch | None:
        if render:
            # An HttpxFetcher cannot render JS; the orchestrator should route
            # render=True elsewhere (Crawl4AIFetcher).
            return None
        async with http_utils.async_session() as client:
            return await _httpx_fetch(client, url, rendered=False)


async def _httpx_fetch(client: httpx.AsyncClient, url: str, *, rendered: bool) -> RawFetch | None:
    start = time.monotonic()
    try:
        response = await client.get(url, headers={"User-Agent": user_agent()})
    except httpx.HTTPError as exc:
        log.warning("httpx_fetch_failed", url=url, error=str(exc))
        return None
    elapsed_ms = int((time.monotonic() - start) * 1000)
    return RawFetch(
        url=url,
        html=response.text,
        status_code=response.status_code,
        rendered=rendered,
        fetch_duration_ms=elapsed_ms,
        headers=dict(response.headers),
    )


@dataclass(slots=True)
class Crawl4AIFetcher:
    """JS-rendered fetcher backed by Crawl4AI's AsyncWebCrawler."""

    wait_for: str | None = None

    async def fetch(self, url: str, *, render: bool) -> RawFetch | None:
        if not render:
            return None
        # Imported lazily so the heavy Crawl4AI/Playwright dependency only
        # loads when the CLI actually runs a live crawl.
        from crawl4ai import AsyncWebCrawler

        start = time.monotonic()
        async with AsyncWebCrawler(verbose=False) as crawler:
            result = await crawler.arun(
                url=url,
                user_agent=user_agent(),
                wait_for=self.wait_for,
                bypass_cache=True,
            )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not result.success:
            log.warning("crawl4ai_fetch_failed", url=url, error=getattr(result, "error_message", None))
            return None
        return RawFetch(
            url=url,
            html=result.html or "",
            status_code=int(result.status_code or 200),
            rendered=True,
            fetch_duration_ms=elapsed_ms,
            headers={},
        )


@dataclass(slots=True)
class ProductionFetcher:
    """Composite production fetcher: Crawl4AI for rendered, httpx for no-JS."""

    rendered: Fetcher
    no_js: Fetcher

    @classmethod
    def default(cls, *, wait_for: str | None = None) -> ProductionFetcher:
        return cls(
            rendered=Crawl4AIFetcher(wait_for=wait_for),
            no_js=HttpxFetcher(),
        )

    async def fetch(self, url: str, *, render: bool) -> RawFetch | None:
        return await (self.rendered if render else self.no_js).fetch(url, render=render)


__all__ = ["Crawl4AIFetcher", "HttpxFetcher", "ProductionFetcher"]
