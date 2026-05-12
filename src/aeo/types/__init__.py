"""Cross-module Pydantic type contracts.

All inter-module data uses these models (PRD §15 invariant 7).
Never pass dicts across module boundaries.
"""

from aeo.types.analyze import (
    CompetitorMention,
    Hallucination,
    MatchResult,
    QueryAnalysis,
)
from aeo.types.audit import AuditResult, CheckResult, Finding
from aeo.types.business import BusinessFacts, BusinessProfile, Location
from aeo.types.crawl import CrawlResult, Heading, ImageRef, PageSnapshot
from aeo.types.diff import ScoreDiff, SimulationDiff
from aeo.types.remediate import Asset, RemediationBundle
from aeo.types.simulate import Citation, ModelResponse, Query
from aeo.types.workflow import CompetitiveIntel, WorkflowError, WorkflowState

__all__ = [
    "Asset",
    "AuditResult",
    "BusinessFacts",
    "BusinessProfile",
    "CheckResult",
    "Citation",
    "CompetitiveIntel",
    "CompetitorMention",
    "CrawlResult",
    "Finding",
    "Hallucination",
    "Heading",
    "ImageRef",
    "Location",
    "MatchResult",
    "ModelResponse",
    "PageSnapshot",
    "Query",
    "QueryAnalysis",
    "RemediationBundle",
    "ScoreDiff",
    "SimulationDiff",
    "WorkflowError",
    "WorkflowState",
]
