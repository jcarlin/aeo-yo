"""Tests for OpenAI Responses API normalizer (pure fn, no network)."""

from __future__ import annotations

from aeo.simulate.models.openai import _normalize


def test_normalize_extracts_url_citation_annotations() -> None:
    raw = {
        "output": [
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "text": "Acme Plumbing has good reviews.",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url": "https://acme.example",
                                "title": "Acme Plumbing Reviews",
                                "start_index": 0,
                                "end_index": 18,
                            }
                        ],
                    }
                ],
            }
        ]
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert citations[0].url == "https://acme.example"
    assert citations[0].title == "Acme Plumbing Reviews"
    assert citations[0].rank == 1


def test_normalize_zero_citations() -> None:
    raw = {
        "output": [
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "hi", "annotations": []}],
            }
        ]
    }
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False


def test_normalize_assigns_increasing_ranks_across_blocks() -> None:
    raw = {
        "output": [
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "text": "x",
                        "annotations": [
                            {"type": "url_citation", "url": "https://a.example", "title": "A"},
                            {"type": "url_citation", "url": "https://b.example", "title": "B"},
                        ],
                    }
                ],
            }
        ]
    }
    citations, _ = _normalize(raw)
    assert [c.rank for c in citations] == [1, 2]
