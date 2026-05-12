"""Analysis types: matcher output, judge output, hallucinations."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CitationType = Literal[
    "source_link",
    "named_in_prose",
    "structured_listing",
    "implicit_reference",
    "none",
]

ContextAccuracy = Literal["accurate", "outdated", "incorrect", "unverifiable", "not_applicable"]

Sentiment = Literal["positive", "neutral", "negative", "none"]

ClaimType = Literal["phone", "hours", "services", "address", "years", "email", "other"]


class MatchResult(BaseModel):
    """Heuristic matching findings fed to the judge."""

    model_config = ConfigDict(extra="forbid")

    name_match_score: float = Field(ge=0.0, le=100.0)  # rapidfuzz token_set_ratio
    url_match: bool
    phone_match: bool
    address_match: bool


class CompetitorMention(BaseModel):
    """One competitor named in an LLM response."""

    model_config = ConfigDict(extra="forbid")

    name: str
    url: str | None = None
    rank: int | None = None
    context_snippet: str = ""


class Hallucination(BaseModel):
    """An LLM-stated fact that contradicts crawled ground truth."""

    model_config = ConfigDict(extra="forbid")

    claim_type: ClaimType
    llm_claim: str
    ground_truth: str
    severity: Literal["low", "medium", "high"] = "medium"


class QueryAnalysis(BaseModel):
    """Structured analysis of one (query, model) response. PRD §8.4."""

    model_config = ConfigDict(extra="forbid")

    appeared: bool
    appearance_confidence: float = Field(ge=0.0, le=1.0)
    rank: int | None = None
    citation_type: CitationType
    context_snippet: str = ""
    context_accuracy: ContextAccuracy
    sentiment: Sentiment
    competitors_mentioned: list[CompetitorMention] = Field(default_factory=list)
    hallucinations: list[Hallucination] = Field(default_factory=list)
    judge_reasoning: str = ""
    judge_model: str
    judge_cost_usd: Decimal = Decimal("0")
