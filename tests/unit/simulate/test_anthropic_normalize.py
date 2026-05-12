"""Tests for Anthropic response normalizer (pure fn, no network)."""

from __future__ import annotations

from aeo.simulate.models.anthropic import _normalize


def test_normalize_extracts_web_search_citations() -> None:
    raw = {
        "content": [
            {"type": "text", "text": "Plumber Acme is great."},
            {
                "type": "tool_use",
                "name": "web_search",
                "input": {"query": "Acme plumber"},
            },
            {
                "type": "tool_result",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": "https://acme-plumbing.example/about",
                        "title": "About Acme Plumbing",
                        "snippet": "Family-owned since 1985.",
                    }
                ],
            },
        ],
        "stop_reason": "end_turn",
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert len(citations) == 1
    assert citations[0].url == "https://acme-plumbing.example/about"
    assert citations[0].title == "About Acme Plumbing"
    assert citations[0].snippet == "Family-owned since 1985."
    assert citations[0].rank == 1


def test_normalize_zero_citations_when_no_web_search_tool_use() -> None:
    raw = {
        "content": [{"type": "text", "text": "I don't know."}],
        "stop_reason": "end_turn",
    }
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False


def test_normalize_handles_empty_content() -> None:
    citations, grounded = _normalize({"content": []})
    assert citations == []
    assert grounded is False


def test_normalize_assigns_increasing_ranks() -> None:
    raw = {
        "content": [
            {
                "type": "tool_result",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": "https://a.example",
                        "title": "A",
                        "snippet": "a",
                    },
                    {
                        "type": "web_search_result",
                        "url": "https://b.example",
                        "title": "B",
                        "snippet": "b",
                    },
                ],
            }
        ]
    }
    citations, _ = _normalize(raw)
    assert [c.rank for c in citations] == [1, 2]
