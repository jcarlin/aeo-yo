"""Tests for Gemini grounding normalizer (pure fn, no network)."""

from __future__ import annotations

from aeo.simulate.models.gemini import _normalize


def test_normalize_extracts_grounding_chunks() -> None:
    raw = {
        "candidates": [
            {
                "content": {"parts": [{"text": "Acme Plumbing is great."}]},
                "grounding_metadata": {
                    "grounding_chunks": [
                        {"web": {"uri": "https://acme.example/about", "title": "About"}},
                        {"web": {"uri": "https://acme.example/svc", "title": "Services"}},
                    ]
                },
            }
        ],
        "usage_metadata": {"prompt_token_count": 30, "candidates_token_count": 80},
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert citations[0].url == "https://acme.example/about"
    assert citations[0].title == "About"
    assert citations[1].url == "https://acme.example/svc"
    assert citations[1].title == "Services"
    assert [c.rank for c in citations] == [1, 2]


def test_normalize_zero_citations_when_no_grounding_metadata() -> None:
    raw = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
    citations, grounded = _normalize(raw)
    assert citations == []
    assert grounded is False


def test_normalize_skips_chunks_without_uri() -> None:
    raw = {
        "candidates": [
            {
                "content": {"parts": [{"text": "x"}]},
                "grounding_metadata": {
                    "grounding_chunks": [
                        {"web": {"title": "no-uri"}},  # missing uri
                        {"web": {"uri": "https://b.example", "title": "B"}},
                    ]
                },
            }
        ]
    }
    citations, grounded = _normalize(raw)
    assert grounded is True
    assert len(citations) == 1
    assert citations[0].url == "https://b.example"


def test_normalize_no_candidates() -> None:
    citations, grounded = _normalize({})
    assert citations == []
    assert grounded is False
