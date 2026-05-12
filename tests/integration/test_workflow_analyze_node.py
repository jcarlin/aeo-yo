"""LangGraph analyze node — consumes simulate-ready state, persists analyses."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

from aeo.orchestrate.workflow import make_analyze_node
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    CrawlRow,
    RunRow,
    SimulationRow,
)
from aeo.simulate.models.judge import JudgeClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.analyze import CompetitorMention, QueryAnalysis
from aeo.types.business import Location
from aeo.types.simulate import Citation, ModelResponse
from aeo.types.workflow import WorkflowState


def _fake_judge_client():
    spec = ModelSpec(
        provider="anthropic",
        api_model_id="claude-sonnet-4-6",
        cost_input_per_mtok=Decimal("3.00"),
        cost_output_per_mtok=Decimal("15.00"),
        grounding="web_search",
    )
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=spec)
    client.judge = AsyncMock(  # type: ignore[method-assign]
        return_value=(
            QueryAnalysis(
                appeared=True,
                appearance_confidence=0.9,
                rank=1,
                citation_type="named_in_prose",
                context_snippet="ok",
                context_accuracy="accurate",
                sentiment="positive",
                competitors_mentioned=[
                    CompetitorMention(name="Joe", url=None, rank=2, context_snippet="")
                ],
                hallucinations=[],
                judge_reasoning="ok",
                judge_model="claude-sonnet-4-6",
                judge_cost_usd=Decimal("0.005"),
            ),
            Decimal("0.005"),
            1000,
            200,
        )
    )
    return client


def _seed(session, run_id: str) -> int:
    biz = BusinessRow(
        domain="acme-plumbing.com",
        name="Acme Plumbing",
        vertical="plumbing",
        city="Denver",
        state="CO",
        phone="555-1234",
        address="123 Main St",
    )
    session.add(biz)
    session.flush()
    session.add(RunRow(id=run_id, business_id=biz.id))
    session.add(
        CrawlRow(
            run_id=run_id,
            snapshot_path="/tmp/none",
            pages_crawled=1,
            crawl_duration_ms=10,
            metadata_json={"business_facts": {"phone": "555-1234"}},
        )
    )
    session.add(
        SimulationRow(
            run_id=run_id,
            business_id=biz.id,
            query="best plumber",
            query_hash="qh1",
            query_shape="direct",
            model_id="claude-sonnet-4-6",
            provider="anthropic",
            response_text="Acme Plumbing serves Denver.",
            grounded=True,
            input_tokens=100,
            output_tokens=100,
            cost_usd=Decimal("0.001"),
            latency_ms=10,
            raw_response_path="",
            run_at=datetime.now(UTC),
        )
    )
    session.flush()
    return biz.id


def _model_response(query_hash: str) -> ModelResponse:
    return ModelResponse(
        model_id="claude-sonnet-4-6",
        provider="anthropic",
        query="best plumber",
        query_hash=query_hash,
        response_text="Acme Plumbing",
        citations=[Citation()],
        grounded=True,
        input_tokens=100,
        output_tokens=100,
        cost_usd=Decimal("0.001"),
        latency_ms=10,
        raw_response_path=__file__,  # any existing path
        run_at=datetime.now(UTC),
        raw={},
    )


async def test_analyze_node_persists_analyses(in_memory_db, make_business) -> None:
    run_id = "r-an-node-1"
    _seed(in_memory_db, run_id)

    @contextmanager
    def session_factory():
        yield in_memory_db

    state = WorkflowState(
        run_id=run_id,
        business=make_business(domain="acme-plumbing.com"),
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        simulation_results=[_model_response("qh1")],
    )

    node = make_analyze_node(
        judge_client_factory=_fake_judge_client,
        judge_sample_rate=1.0,
        session_factory=session_factory,
    )
    result = await node(state)
    assert "analyses" in result
    assert len(result["analyses"]) == 1
    # Persisted to DB
    assert in_memory_db.query(AnalysisRow).count() == 1


async def test_analyze_node_skips_when_no_simulations(
    in_memory_db, make_business
) -> None:
    @contextmanager
    def session_factory():
        yield in_memory_db

    state = WorkflowState(
        run_id="r-an-node-skip",
        business=make_business(),
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        simulation_results=[],
    )
    node = make_analyze_node(
        judge_client_factory=_fake_judge_client,
        judge_sample_rate=1.0,
        session_factory=session_factory,
    )
    result = await node(state)
    assert result == {}
