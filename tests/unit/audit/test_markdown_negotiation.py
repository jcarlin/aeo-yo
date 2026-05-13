"""markdown_negotiation checker — A6, iAR-parity."""

from __future__ import annotations

from aeo.audit.checkers import markdown_negotiation
from aeo.types.crawl import MarkdownProbe
from tests.unit.audit.conftest import make_crawl


def _probe(*, content_type: str = "text/html", vary_accept: bool = False, markdown: bool = False) -> MarkdownProbe:
    return MarkdownProbe(
        status_code=200,
        content_type=content_type,
        body_starts_with_markdown_signal=markdown,
        vary_accept=vary_accept,
    )


def test_markdown_returned_full_credit() -> None:
    crawl = make_crawl(
        markdown_negotiation=_probe(content_type="text/markdown", markdown=True)
    )
    result = markdown_negotiation.check(crawl)
    assert result.points_earned == 4.0
    assert result.status == "pass"
    assert result.findings == []


def test_html_with_vary_accept_partial_credit() -> None:
    crawl = make_crawl(
        markdown_negotiation=_probe(content_type="text/html", vary_accept=True, markdown=False)
    )
    result = markdown_negotiation.check(crawl)
    assert result.points_earned == 2.0
    assert result.status == "warn"
    assert any("Vary" in f.message or "vary" in f.message.lower() for f in result.findings)


def test_html_no_vary_zero_credit() -> None:
    crawl = make_crawl(
        markdown_negotiation=_probe(content_type="text/html", vary_accept=False, markdown=False)
    )
    result = markdown_negotiation.check(crawl)
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert result.findings  # non-empty


def test_no_probe_soft_warn() -> None:
    """Probe missing entirely (network failure during crawl) → soft-warn, 0pt."""
    crawl = make_crawl(markdown_negotiation=None)
    result = markdown_negotiation.check(crawl)
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert result.findings
    assert any("probe" in f.message.lower() or "negotiation" in f.message.lower() for f in result.findings)
