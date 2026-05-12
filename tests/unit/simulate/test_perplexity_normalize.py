"""Tests for Perplexity (Sonar) normalizer (pure fn, no network)."""

from __future__ import annotations

from aeo.simulate.models.perplexity import _normalize


def test_normalize_extracts_citation_urls() -> None:
    raw = {
        "id": "x",
        "model": "sonar-pro",
        "choices": [{"message": {"role": "assistant", "content": "Acme is great."}}],
        "citations": [
            "https://acme.example/about",
            "https://acme.example/services",
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 100},
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert [c.url for c in citations] == [
        "https://acme.example/about",
        "https://acme.example/services",
    ]
    assert citations[0].rank == 1
    assert citations[1].rank == 2
    # Perplexity citations come as bare URLs — no title/snippet provided.
    assert citations[0].title is None
    assert citations[0].snippet is None


def test_normalize_zero_citations() -> None:
    raw = {"choices": [{"message": {"content": "I don't know."}}], "citations": []}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False


def test_normalize_missing_citations_key() -> None:
    """A response missing the `citations` key entirely (degenerate) → empty + ungrounded."""
    raw = {"choices": [{"message": {"content": "hi"}}]}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False
