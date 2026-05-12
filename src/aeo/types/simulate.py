"""Simulation types: queries, citations, model responses."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

QueryShape = Literal["direct", "problem", "comparative", "longtail", "branded"]


class Query(BaseModel):
    """One query in a query bank."""

    model_config = ConfigDict(extra="forbid")

    text: str
    shape: QueryShape
    template_id: str  # `direct[0]`, `branded[2]`, etc.
    interpolated_from: str  # raw template string before substitution
    business_context: dict[str, str] = Field(default_factory=dict)

    @cached_property
    def hash(self) -> str:
        """Stable 16-char hash for use in paths and DB joins."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:16]


class Citation(BaseModel):
    """One citation extracted from a model response."""

    model_config = ConfigDict(extra="forbid")

    url: str | None = None
    title: str | None = None
    snippet: str | None = None
    rank: int | None = None  # If listed/numbered in response


class ModelResponse(BaseModel):
    """One (query, model) response. PRD §8.3."""

    model_config = ConfigDict(extra="forbid")

    model_id: str
    provider: Literal["anthropic", "openai", "perplexity", "google"]
    query: str
    query_hash: str
    response_text: str
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    latency_ms: int = 0
    raw_response_path: Path  # Filesystem path to full JSON snapshot
    run_at: AwareDatetime
    raw: dict[str, Any] = Field(default_factory=dict)  # Provider response (for audit)
