"""Analysis types: matcher output, judge output, hallucinations."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ConfidenceBand = Literal["low", "medium", "high"]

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


class QueryConfidence(BaseModel):
    """Cross-model agreement summary for one query within a run.

    Computed on-read from `AnalysisRow ↔ SimulationRow`. No materialized table
    — Phase 5 may revisit this once leaderboard latency demands it.
    """

    model_config = ConfigDict(extra="forbid")

    query_hash: str
    business_id: int
    n_models: int = Field(ge=1)
    n_appeared: int = Field(ge=0)
    agreement: float = Field(ge=0.0, le=1.0)
    confidence: ConfidenceBand
    disagreement_flag: bool


class AnalyzeResult(BaseModel):
    """Outcome of one analyze run, returned by `run_analyze`."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    analyses: list[QueryAnalysis] = Field(default_factory=list)
    judge_cost_usd: Decimal = Decimal("0")
    n_judged: int = 0
    n_heuristic_only: int = 0
    errors: list[str] = Field(default_factory=list)
