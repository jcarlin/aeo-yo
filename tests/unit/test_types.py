"""Pydantic type contract round-trips and constraints."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from aeo.types import (
    Asset,
    AuditResult,
    BusinessFacts,
    BusinessProfile,
    CheckResult,
    Citation,
    CompetitorMention,
    CrawlResult,
    Finding,
    Hallucination,
    Location,
    MatchResult,
    ModelResponse,
    Query,
    QueryAnalysis,
    RemediationBundle,
    WorkflowError,
    WorkflowState,
)


def _now() -> datetime:
    return datetime.now(UTC)


def test_business_profile_roundtrip() -> None:
    bp = BusinessProfile(
        domain="acme.com",
        name="Acme Plumbing",
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        phone="+13035551234",
    )
    data = bp.model_dump_json()
    restored = BusinessProfile.model_validate_json(data)
    assert restored == bp


def test_query_hash_stable() -> None:
    q1 = Query(
        text="best plumber in Denver",
        shape="direct",
        template_id="direct[0]",
        interpolated_from="best plumber in {city}",
    )
    q2 = Query(
        text="best plumber in Denver",
        shape="direct",
        template_id="direct[0]",
        interpolated_from="best plumber in {city}",
    )
    assert q1.hash == q2.hash
    assert len(q1.hash) == 16


def test_check_result_validates_positive_points() -> None:
    with pytest.raises(ValidationError):
        CheckResult(
            checker_id="x",
            points_earned=-1.0,
            points_possible=10.0,
            status="pass",
        )
    with pytest.raises(ValidationError):
        CheckResult(
            checker_id="x",
            points_earned=5.0,
            points_possible=0.0,  # gt=0
            status="pass",
        )


def test_audit_result_required_fields() -> None:
    audit = AuditResult(
        run_id="run-1",
        score_total=72.5,
        band="Adequate",
        check_results=[
            CheckResult(
                checker_id="robots_txt",
                points_earned=10,
                points_possible=10,
                status="pass",
            )
        ],
        completed_at=_now(),
    )
    assert audit.score_max == 100.0
    # extra=forbid
    with pytest.raises(ValidationError):
        AuditResult.model_validate({**audit.model_dump(), "rogue_field": 1})


def test_workflow_state_extra_forbid() -> None:
    state = WorkflowState(
        run_id="run-1",
        business=BusinessProfile(
            domain="acme.com",
            name="Acme",
            vertical="plumbing",
            location=Location(city="Denver"),
        ),
        vertical="plumbing",
        location=Location(city="Denver"),
    )
    with pytest.raises(ValidationError):
        WorkflowState.model_validate({**state.model_dump(), "ghost": "x"})


def test_model_response_cost_is_decimal() -> None:
    resp = ModelResponse(
        model_id="claude-opus-4-7",
        provider="anthropic",
        query="best plumber denver",
        query_hash="abcd" * 4,
        response_text="The top plumber is ...",
        citations=[Citation(url="https://example.com", title="Example")],
        grounded=True,
        input_tokens=100,
        output_tokens=200,
        cost_usd=Decimal("0.0123"),
        latency_ms=1500,
        raw_response_path="/tmp/x.json",
        run_at=_now(),
    )
    assert resp.cost_usd == Decimal("0.0123")
    # JSON round trip preserves Decimal
    restored = ModelResponse.model_validate_json(resp.model_dump_json())
    assert restored.cost_usd == resp.cost_usd


def test_query_analysis_confidence_bounded() -> None:
    with pytest.raises(ValidationError):
        QueryAnalysis(
            appeared=True,
            appearance_confidence=1.5,  # gt 1.0
            citation_type="named_in_prose",
            context_accuracy="accurate",
            sentiment="positive",
            judge_model="claude-sonnet-4-6",
        )


def test_hallucination_required_fields() -> None:
    h = Hallucination(
        claim_type="phone",
        llm_claim="(555) 000-0000",
        ground_truth="(303) 555-1234",
        severity="high",
    )
    assert h.claim_type == "phone"


def test_remediation_bundle_path_type() -> None:
    bundle = RemediationBundle(
        domain="acme.com",
        run_id="run-1",
        output_dir=Path("/tmp/acme.com"),
        generated_at=_now(),
        assets=[
            Asset(
                asset_type="llms_txt",
                filename="llms.txt",
                content="# Acme\n",
                content_hash="abc",
                generated_at=_now(),
            )
        ],
    )
    assert isinstance(bundle.output_dir, Path)


def test_crawl_result_business_facts_default() -> None:
    cr = CrawlResult(
        run_id="r1",
        domain="acme.com",
        snapshot_dir=Path("/tmp/r1"),
        crawl_duration_ms=1000,
        pages_attempted=5,
        pages_succeeded=5,
        started_at=_now(),
        completed_at=_now(),
    )
    assert isinstance(cr.business_facts, BusinessFacts)
    assert cr.business_facts.phone is None


def test_finding_severity_literal() -> None:
    with pytest.raises(ValidationError):
        Finding(severity="oopsie", message="x")  # type: ignore[arg-type]


def test_competitor_mention_url_optional() -> None:
    cm = CompetitorMention(name="Joe's Plumbing")
    assert cm.url is None


def test_match_result_score_bounds() -> None:
    with pytest.raises(ValidationError):
        MatchResult(
            name_match_score=101.0,
            url_match=False,
            phone_match=False,
            address_match=False,
        )


def test_workflow_error_roundtrip() -> None:
    err = WorkflowError(
        node="crawl",
        error_type="TimeoutError",
        message="took too long",
        occurred_at=_now(),
    )
    restored = WorkflowError.model_validate_json(err.model_dump_json())
    assert restored == err
