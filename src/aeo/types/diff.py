"""Before/after diff types."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ScoreDiff(BaseModel):
    """Per-check audit score delta between baseline and after runs."""

    model_config = ConfigDict(extra="forbid")

    baseline_run_id: str
    after_run_id: str
    baseline_score: float
    after_score: float
    delta: float
    per_check: dict[str, float] = Field(default_factory=dict)  # checker_id -> delta


class SimulationDiff(BaseModel):
    """Per-query x per-model visibility lift between baseline and after runs."""

    model_config = ConfigDict(extra="forbid")

    baseline_run_id: str
    after_run_id: str
    queries_lift: dict[str, float] = Field(default_factory=dict)  # query_hash -> lift
    per_model: dict[str, float] = Field(default_factory=dict)  # model_id -> overall lift
    appearances_gained: int = 0
    appearances_lost: int = 0
    rank_improvements: int = 0  # count of queries where rank improved
    rank_regressions: int = 0
