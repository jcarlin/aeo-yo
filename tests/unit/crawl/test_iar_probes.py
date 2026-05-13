"""Tests for iAR-parity probes added to crawl_site.

Covers:
- `_probe_markdown_negotiation` (A3): GET / with Accept: text/markdown.
- `_fetch_auxiliary_files` candidate-path fallback for well-known paths (A4).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from aeo.crawl.ingest import (
    AUX_FILE_BASENAMES,
    Fetcher,
    RawFetch,
    _fetch_auxiliary_files,
    _probe_markdown_negotiation,
)
from aeo.crawl.politeness import RateLimiter
from aeo.types.crawl import AuxFile, MarkdownProbe


class _ScriptedFetcher:
    """Returns canned responses keyed by (url, request_headers tuple)."""

    def __init__(self, responses: dict[str, RawFetch | None]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    async def fetch(
        self,
        url: str,
        *,
        render: bool,
        request_headers: dict[str, str] | None = None,
    ) -> RawFetch | None:
        self.calls.append({"url": url, "render": render, "request_headers": request_headers})
        return self.responses.get(url)


# ---------------------------------------------------------------------------
# A3 — markdown negotiation probe
# ---------------------------------------------------------------------------


async def test_probe_markdown_negotiation_honored() -> None:
    """Server returns Content-Type: text/markdown → MarkdownProbe with the markdown signal."""
    fetcher = _ScriptedFetcher(
        {
            "https://x.example/": RawFetch(
                url="https://x.example/",
                html="# heading\n\nhello",
                status_code=200,
                rendered=False,
                headers={"Content-Type": "text/markdown; charset=utf-8"},
            )
        }
    )
    probe = await _probe_markdown_negotiation(
        fetcher=fetcher, base_url="https://x.example/", limiter=RateLimiter.from_settings()
    )
    assert probe is not None
    assert isinstance(probe, MarkdownProbe)
    assert probe.status_code == 200
    assert probe.content_type.startswith("text/markdown")
    assert probe.body_starts_with_markdown_signal is True
    assert probe.vary_accept is False
    # The probe must have set the request header (one Accept call).
    sent = [c for c in fetcher.calls if c["url"] == "https://x.example/"]
    assert sent and sent[0]["request_headers"] == {"Accept": "text/markdown"}


async def test_probe_markdown_negotiation_html_with_vary_accept() -> None:
    """Server returns HTML but advertises Vary: Accept → vary_accept=True, content stays HTML."""
    fetcher = _ScriptedFetcher(
        {
            "https://x.example/": RawFetch(
                url="https://x.example/",
                html="<html><body>hi</body></html>",
                status_code=200,
                rendered=False,
                headers={"Content-Type": "text/html; charset=utf-8", "Vary": "Accept, Cookie"},
            )
        }
    )
    probe = await _probe_markdown_negotiation(
        fetcher=fetcher, base_url="https://x.example/", limiter=RateLimiter.from_settings()
    )
    assert probe is not None
    assert probe.content_type.startswith("text/html")
    assert probe.body_starts_with_markdown_signal is False
    assert probe.vary_accept is True


async def test_probe_markdown_negotiation_returns_none_on_fetch_failure() -> None:
    fetcher = _ScriptedFetcher({})  # no response
    probe = await _probe_markdown_negotiation(
        fetcher=fetcher, base_url="https://x.example/", limiter=RateLimiter.from_settings()
    )
    assert probe is None


# ---------------------------------------------------------------------------
# A4 — _fetch_auxiliary_files with candidate-path fallback
# ---------------------------------------------------------------------------


def _aux_url(host: str, path: str) -> str:
    return f"https://{host}/{path.lstrip('/')}"


async def test_aux_files_returns_auxfile_objects(tmp_path: Path) -> None:
    """Existing aux files should now arrive as AuxFile, not bare str."""
    host = "example.com"
    base = f"https://{host}/"
    fetcher = _ScriptedFetcher(
        {
            _aux_url(host, "robots.txt"): RawFetch(
                url=_aux_url(host, "robots.txt"),
                html="User-agent: *\nAllow: /\n",
                status_code=200,
                rendered=False,
                headers={"content-type": "text/plain"},
            ),
            _aux_url(host, "sitemap.xml"): RawFetch(
                url=_aux_url(host, "sitemap.xml"),
                html="<urlset/>",
                status_code=200,
                rendered=False,
                headers={"content-type": "application/xml"},
            ),
        }
    )
    aux = await _fetch_auxiliary_files(
        fetcher=fetcher, base_url=base, limiter=RateLimiter.from_settings()
    )
    assert isinstance(aux["robots.txt"], AuxFile)
    assert aux["robots.txt"].body.startswith("User-agent")
    assert aux["robots.txt"].status_code == 200
    assert isinstance(aux["sitemap.xml"], AuxFile)
    assert aux["llms.txt"] is None  # not served


async def test_aux_files_candidate_path_fallback_for_mcp_card() -> None:
    """`mcp_server_card` tries 3 candidate paths and stops at the first 200."""
    host = "example.com"
    base = f"https://{host}/"
    fetcher = _ScriptedFetcher(
        {
            # First two candidate paths 404; third one returns content.
            _aux_url(host, ".well-known/mcp/server-card.json"): RawFetch(
                url=_aux_url(host, ".well-known/mcp/server-card.json"),
                html="",
                status_code=404,
                rendered=False,
                headers={},
            ),
            _aux_url(host, ".well-known/mcp/server-cards.json"): RawFetch(
                url=_aux_url(host, ".well-known/mcp/server-cards.json"),
                html="",
                status_code=404,
                rendered=False,
                headers={},
            ),
            _aux_url(host, ".well-known/mcp.json"): RawFetch(
                url=_aux_url(host, ".well-known/mcp.json"),
                html='{"serverInfo": {"name": "x"}}',
                status_code=200,
                rendered=False,
                headers={"content-type": "application/json"},
            ),
        }
    )
    aux = await _fetch_auxiliary_files(
        fetcher=fetcher, base_url=base, limiter=RateLimiter.from_settings()
    )
    assert aux["mcp_server_card"] is not None
    assert aux["mcp_server_card"].body.startswith("{")
    assert aux["mcp_server_card"].status_code == 200


async def test_aux_files_all_candidate_paths_missing_yields_none() -> None:
    fetcher = _ScriptedFetcher({})  # nothing served
    aux = await _fetch_auxiliary_files(
        fetcher=fetcher, base_url="https://example.com/", limiter=RateLimiter.from_settings()
    )
    assert aux["mcp_server_card"] is None
    assert aux["agent_skills_index"] is None
    assert aux["web_bot_auth"] is None


def test_aux_file_basenames_includes_well_known() -> None:
    """Sanity check: FileFetcher's basename allowlist now covers the 3 new probes."""
    expected_new = {
        ".well-known/http-message-signatures-directory",
        ".well-known/mcp/server-card.json",
        ".well-known/mcp.json",
        ".well-known/agent-skills/index.json",
    }
    assert expected_new.issubset(set(AUX_FILE_BASENAMES))
