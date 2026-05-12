"""Antibot challenge-page detection (`aeo.crawl.antibot`).

Per Risk R1 mitigation: Cloudflare/challenge pages must surface as a
structured AntiBotBlock the audit can record as a check result — never a
crash. False positives must be rare; we don't want to mark a healthy site
as blocked.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aeo.crawl import antibot

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sites"


def test_cloudflare_challenge_fixture_detected() -> None:
    html = (FIXTURES / "cloudflare_challenge" / "index.html").read_text(encoding="utf-8")
    block = antibot.detect_antibot(html=html, status_code=200, headers={})
    assert block is not None
    assert block.platform == "cloudflare"
    assert "challenge" in block.signal.lower() or "browser" in block.signal.lower()


def test_cloudflare_via_server_header_with_503_status_detected() -> None:
    block = antibot.detect_antibot(
        html="<html><body>blocked</body></html>",
        status_code=503,
        headers={"Server": "cloudflare", "cf-mitigated": "challenge"},
    )
    assert block is not None
    assert block.platform == "cloudflare"


@pytest.mark.parametrize(
    "fixture",
    ["wordpress", "wix", "squarespace", "webflow", "duda", "raw_html", "react_spa"],
)
def test_normal_fixtures_are_not_false_positives(fixture: str) -> None:
    html = (FIXTURES / fixture / "index.html").read_text(encoding="utf-8")
    block = antibot.detect_antibot(html=html, status_code=200, headers={"Server": "nginx"})
    assert block is None, f"{fixture} flagged as antibot: {block}"


def test_blank_response_is_not_a_block() -> None:
    block = antibot.detect_antibot(html="", status_code=200, headers={})
    assert block is None
