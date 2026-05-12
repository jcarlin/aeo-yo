"""Per-provider grounding tool configuration.

Each provider expresses "use web grounding" via a different SDK shape;
this module hides that variance so clients pass the result straight to
their respective `create()` calls as **kwargs.
"""

from __future__ import annotations

from typing import Any

from aeo.simulate.models_config import ModelSpec


def grounding_kwargs(spec: ModelSpec) -> dict[str, Any]:
    """Return the provider-specific kwargs that enable web grounding."""
    if spec.grounding == "web_search":
        return {"tools": [{"type": "web_search_20250305", "name": "web_search"}]}
    if spec.grounding == "web_search_preview":
        return {"tools": [{"type": "web_search_preview"}]}
    if spec.grounding == "google_search":
        return {"tools": [{"google_search": {}}]}
    if spec.grounding == "native":
        return {}
    raise ValueError(f"Unknown grounding mode: {spec.grounding}")
