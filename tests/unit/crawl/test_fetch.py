"""Production fetcher unit tests using httpx MockTransport.

The full live behavior is exercised by the Phase 1 manual live-smoke gate.
These tests only verify wire-level contract: the fetcher constructs the
right HTTP request and converts the response into a RawFetch.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from aeo.crawl import fetch as fetch_module
from aeo.crawl.fetch import HttpxFetcher, ProductionFetcher
from aeo.utils import http as http_utils


class _MockSession:
    def __init__(self, transport: httpx.MockTransport) -> None:
        self._transport = transport

    async def __aenter__(self) -> httpx.AsyncClient:
        self._client = httpx.AsyncClient(transport=self._transport)
        return self._client

    async def __aexit__(self, *exc_info: object) -> None:
        await self._client.aclose()


@pytest.fixture
def patch_http(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """Install a MockTransport in place of http_utils.async_session."""

    def _install(handler):  # type: ignore[no-untyped-def]
        transport = httpx.MockTransport(handler)

        def factory() -> AsyncIterator[httpx.AsyncClient]:
            return _MockSession(transport)  # type: ignore[return-value]

        monkeypatch.setattr(http_utils, "async_session", factory)
        monkeypatch.setattr(fetch_module.http_utils, "async_session", factory)

    return _install


async def test_httpx_fetcher_returns_none_when_render_requested() -> None:
    """Render=True must short-circuit on HttpxFetcher — it has no JS engine."""
    fetcher = HttpxFetcher()
    assert await fetcher.fetch("https://x.example/", render=True) is None


async def test_httpx_fetcher_returns_rawfetch_on_success(patch_http) -> None:  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        assert "AEO-Auditor" in request.headers["user-agent"]
        return httpx.Response(200, text="<html>ok</html>", headers={"Server": "nginx"})

    patch_http(handler)
    raw = await HttpxFetcher().fetch("https://x.example/", render=False)
    assert raw is not None
    assert raw.html == "<html>ok</html>"
    assert raw.status_code == 200
    assert raw.rendered is False
    assert "server" in {k.lower() for k in raw.headers}


async def test_httpx_fetcher_returns_none_on_transport_error(patch_http) -> None:  # type: ignore[no-untyped-def]
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom")

    patch_http(handler)
    assert await HttpxFetcher().fetch("https://x.example/", render=False) is None


async def test_httpx_fetcher_passes_request_headers_through(patch_http) -> None:  # type: ignore[no-untyped-def]
    """Markdown-negotiation probe needs Accept: text/markdown to reach the server."""
    seen_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update({k.lower(): v for k, v in request.headers.items()})
        return httpx.Response(200, text="# heading\n", headers={"Content-Type": "text/markdown"})

    patch_http(handler)
    raw = await HttpxFetcher().fetch(
        "https://x.example/", render=False, request_headers={"Accept": "text/markdown"}
    )
    assert raw is not None
    assert seen_headers.get("accept") == "text/markdown"
    # User-Agent must still be set automatically — request_headers augments, not replaces.
    assert "AEO-Auditor" in seen_headers.get("user-agent", "")


async def test_production_fetcher_dispatches_by_render_flag() -> None:
    """Verify dispatch by render flag without invoking real fetchers."""
    from aeo.crawl.ingest import RawFetch

    rendered_calls: list[str] = []
    no_js_calls: list[str] = []

    class _RenderedStub:
        async def fetch(
            self,
            url: str,
            *,
            render: bool,
            request_headers: dict[str, str] | None = None,
        ) -> RawFetch | None:
            rendered_calls.append(url)
            return RawFetch(url=url, html="rendered", status_code=200, rendered=True)

    class _NoJsStub:
        async def fetch(
            self,
            url: str,
            *,
            render: bool,
            request_headers: dict[str, str] | None = None,
        ) -> RawFetch | None:
            no_js_calls.append(url)
            return RawFetch(url=url, html="no-js", status_code=200, rendered=False)

    pf = ProductionFetcher(rendered=_RenderedStub(), no_js=_NoJsStub())

    rendered = await pf.fetch("https://x.example/", render=True)
    no_js = await pf.fetch("https://x.example/", render=False)

    assert rendered is not None
    assert rendered.html == "rendered"
    assert no_js is not None
    assert no_js.html == "no-js"
    assert rendered_calls == ["https://x.example/"]
    assert no_js_calls == ["https://x.example/"]
