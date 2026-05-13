"""Pydantic boundary types added for the iAR-parity audit checkers.

`AuxFile` wraps the existing aux-file payloads with their status code +
headers (needed by `markdown_negotiation` and future header-aware probes).
`MarkdownProbe` is the structured result of the Accept: text/markdown probe.

See docs/IAR-PARITY-PLAN.md decisions C and D, and
docs/IAR-PARITY-HYBRID-PLAN.md Part A.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from aeo.types.crawl import AuxFile, CrawlResult, MarkdownProbe


def test_aux_file_validates_fields() -> None:
    aux = AuxFile(body="hello", status_code=200, headers={"content-type": "text/plain"})
    assert aux.body == "hello"
    assert aux.status_code == 200
    assert aux.headers["content-type"] == "text/plain"


def test_aux_file_forbids_extras() -> None:
    with pytest.raises(ValidationError):
        AuxFile(body="x", status_code=200, headers={}, junk="nope")  # type: ignore[call-arg]


def test_markdown_probe_validates_fields() -> None:
    probe = MarkdownProbe(
        status_code=200,
        content_type="text/markdown",
        body_starts_with_markdown_signal=True,
        vary_accept=False,
    )
    assert probe.content_type == "text/markdown"
    assert probe.body_starts_with_markdown_signal is True
    assert probe.vary_accept is False


def test_markdown_probe_forbids_extras() -> None:
    with pytest.raises(ValidationError):
        MarkdownProbe(  # type: ignore[call-arg]
            status_code=200,
            content_type="text/markdown",
            body_starts_with_markdown_signal=True,
            vary_accept=False,
            junk="nope",
        )


def test_crawl_result_accepts_new_aux_fields_as_none(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """The 4 new iAR-parity fields default to None and the model stays constructible."""
    from datetime import UTC, datetime

    crawl = CrawlResult(
        run_id="r1",
        domain="example.com",
        snapshot_dir=tmp_path,
        crawl_duration_ms=0,
        pages_attempted=0,
        pages_succeeded=0,
        started_at=datetime.now(UTC),
        completed_at=datetime.now(UTC),
    )
    assert crawl.markdown_negotiation is None
    assert crawl.web_bot_auth_directory_content is None
    assert crawl.mcp_server_card_content is None
    assert crawl.agent_skills_index_content is None
