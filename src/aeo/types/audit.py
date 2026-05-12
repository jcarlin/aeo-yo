"""Audit checker output types."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

CheckStatus = Literal["pass", "warn", "fail"]
ScoreBand = Literal["Critical", "Poor", "Adequate", "Strong"]


class Finding(BaseModel):
    """A single issue surfaced by a checker."""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["info", "warn", "error"]
    message: str
    location: str = ""  # URL or path; empty if site-wide
    remediation_hint: str | None = None
    raw_evidence: dict[str, Any] = Field(default_factory=dict)


class CheckResult(BaseModel):
    """One checker's verdict. PRD §8.2."""

    model_config = ConfigDict(extra="forbid")

    checker_id: str
    points_earned: float = Field(ge=0)
    points_possible: float = Field(gt=0)
    status: CheckStatus
    findings: list[Finding] = Field(default_factory=list)
    raw_evidence: dict[str, Any] = Field(default_factory=dict)


class AuditResult(BaseModel):
    """Composite audit verdict for a crawled site."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    score_total: float
    score_max: float = 100.0
    band: ScoreBand
    check_results: list[CheckResult]
    completed_at: AwareDatetime
