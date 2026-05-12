"""Per-provider grounding kwargs."""

from __future__ import annotations

from decimal import Decimal

from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models_config import ModelSpec


def _spec(provider: str, grounding: str) -> ModelSpec:
    return ModelSpec(
        provider=provider,  # type: ignore[arg-type]
        api_model_id="x",
        cost_input_per_mtok=Decimal("1"),
        cost_output_per_mtok=Decimal("1"),
        grounding=grounding,  # type: ignore[arg-type]
    )


def test_anthropic_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("anthropic", "web_search"))
    assert kw == {"tools": [{"type": "web_search_20250305", "name": "web_search"}]}


def test_openai_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("openai", "web_search_preview"))
    assert kw == {"tools": [{"type": "web_search_preview"}]}


def test_gemini_grounding_kwargs() -> None:
    kw = grounding_kwargs(_spec("google", "google_search"))
    assert kw == {"tools": [{"google_search": {}}]}


def test_perplexity_native_grounding_returns_empty_kwargs() -> None:
    assert grounding_kwargs(_spec("perplexity", "native")) == {}
