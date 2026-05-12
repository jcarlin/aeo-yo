"""LangGraph workflow state and error types. PRD §8.8."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aeo.types.analyze import QueryAnalysis
from aeo.types.audit import AuditResult
from aeo.types.business import BusinessProfile, Location
from aeo.types.crawl import CrawlResult
from aeo.types.remediate import RemediationBundle
from aeo.types.simulate import ModelResponse


class CompetitiveIntel(BaseModel):
    """Per-run competitive intelligence summary (Phase 5)."""

    model_config = ConfigDict(extra="forbid")

    competitors_seen: list[str] = Field(default_factory=list)
    target_leaderboard_rank: int | None = None
    total_market_size: int = 0  # distinct competitors observed in (vertical, city)


class WorkflowError(BaseModel):
    """One non-fatal error captured during a workflow run."""

    model_config = ConfigDict(extra="forbid")

    node: str
    error_type: str
    message: str
    occurred_at: AwareDatetime


class WorkflowState(BaseModel):
    """Shared state passed between LangGraph nodes.

    `extra="forbid"` per PRD §8.8 risk mitigation — prevents accidental
    state drift across phases.
    """

    model_config = ConfigDict(extra="forbid")

    run_id: str
    business: BusinessProfile
    vertical: str
    location: Location

    crawl_result: CrawlResult | None = None
    audit_result: AuditResult | None = None
    simulation_results: list[ModelResponse] = Field(default_factory=list)
    analyses: list[QueryAnalysis] = Field(default_factory=list)
    competitive_intel: CompetitiveIntel | None = None
    remediation_assets: RemediationBundle | None = None
    report_path: Path | None = None

    errors: list[WorkflowError] = Field(default_factory=list)
    cost_total_usd: Decimal = Decimal("0")
    started_at: AwareDatetime | None = None
    completed_at: AwareDatetime | None = None
