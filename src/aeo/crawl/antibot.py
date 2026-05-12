"""Antibot challenge-page detection.

Per Risk R1: Cloudflare and similar bot-mitigation pages must surface as a
structured `AntiBotBlock` object. The audit treats this as a finding
("site blocks programmatic crawlers — agents can't see this either"), not
a crash. False positives are worse than false negatives here.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_CF_HTML_SIGNATURES = (
    re.compile(r"/cdn-cgi/challenge-platform/", re.IGNORECASE),
    re.compile(r"checking your browser before", re.IGNORECASE),
    re.compile(r"<title>\s*just a moment", re.IGNORECASE),
    re.compile(r"DDoS protection by\s*<a[^>]*cloudflare", re.IGNORECASE),
)

_DATADOME_SIGNATURES = (re.compile(r"datadome", re.IGNORECASE),)


class AntiBotBlock(BaseModel):
    """Structured signal that a fetched page is a bot-mitigation challenge."""

    model_config = ConfigDict(extra="forbid")

    platform: str  # "cloudflare", "datadome", ...
    signal: str  # which signature matched
    status_code: int
    raw_evidence: dict[str, Any] = Field(default_factory=dict)


def _server_is(headers: dict[str, str], needle: str) -> bool:
    return any(
        name.lower() == "server" and needle in value.lower() for name, value in headers.items()
    )


def _has_header(headers: dict[str, str], name: str) -> bool:
    return any(k.lower() == name.lower() for k in headers)


def _detect_cloudflare(html: str, status_code: int, headers: dict[str, str]) -> AntiBotBlock | None:
    for sig in _CF_HTML_SIGNATURES:
        match = sig.search(html)
        if match:
            return AntiBotBlock(
                platform="cloudflare",
                signal=f"html-signature: {sig.pattern!r}",
                status_code=status_code,
                raw_evidence={"matched": match.group(0)[:80]},
            )

    cf_mitigated = _has_header(headers, "cf-mitigated")
    is_cf_server = _server_is(headers, "cloudflare")
    if status_code in (403, 503) and (cf_mitigated or is_cf_server):
        return AntiBotBlock(
            platform="cloudflare",
            signal=f"status {status_code} with cloudflare server/cf-mitigated header",
            status_code=status_code,
            raw_evidence={
                "headers": {
                    k: v for k, v in headers.items() if k.lower().startswith(("cf", "server"))
                }
            },
        )
    return None


def _detect_datadome(html: str, status_code: int, headers: dict[str, str]) -> AntiBotBlock | None:
    if status_code in (403, 503) and any("datadome" in v.lower() for v in headers.values()):
        return AntiBotBlock(
            platform="datadome",
            signal="status with datadome header",
            status_code=status_code,
        )
    for sig in _DATADOME_SIGNATURES:
        # Datadome's challenge page contains "datadome" plus a captcha.
        if sig.search(html) and "captcha" in html.lower():
            return AntiBotBlock(
                platform="datadome",
                signal="html-signature with captcha",
                status_code=status_code,
            )
    return None


def detect_antibot(
    *,
    html: str,
    status_code: int,
    headers: dict[str, str] | None = None,
) -> AntiBotBlock | None:
    """Return an AntiBotBlock if the page is a known challenge surface, else None."""
    headers = headers or {}
    return _detect_cloudflare(html, status_code, headers) or _detect_datadome(
        html, status_code, headers
    )
