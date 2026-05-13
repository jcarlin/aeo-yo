"""mcp_server_card checker — A9, iAR-parity (SEP-1649 / SEP-2127)."""

from __future__ import annotations

import json

from aeo.audit.checkers import mcp_server_card
from tests.unit.audit.conftest import make_crawl


def test_valid_card_full_credit() -> None:
    payload = json.dumps(
        {
            "serverInfo": {"name": "example", "version": "1.0"},
            "capabilities": {"tools": [{"name": "scan_site"}]},
            "transport": {"endpoint": "https://example.com/mcp"},
        }
    )
    result = mcp_server_card.check(make_crawl(mcp_server_card_content=payload))
    assert result.points_earned == 4.0
    assert result.status == "pass"
    assert result.findings == []


def test_partial_card_partial_credit() -> None:
    """JSON parses but missing required keys (no `capabilities`) → 2pt warn."""
    payload = json.dumps({"serverInfo": {"name": "example", "version": "1.0"}})
    result = mcp_server_card.check(make_crawl(mcp_server_card_content=payload))
    assert result.points_earned == 2.0
    assert result.status == "warn"
    assert result.findings


def test_missing_soft_warn() -> None:
    result = mcp_server_card.check(make_crawl(mcp_server_card_content=None))
    assert result.points_earned == 0.0
    assert result.status == "warn"


def test_invalid_json_partial_credit() -> None:
    result = mcp_server_card.check(make_crawl(mcp_server_card_content="not json"))
    assert result.points_earned == 1.0
    assert result.status == "warn"
