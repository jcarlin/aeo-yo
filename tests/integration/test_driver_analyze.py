"""Driver-level analyze entry point.

Wraps `runner.run_analyze_for_run` for the CLI / DAG to call. Owns the
`dry_run` short-circuit and the default judge-client factory choice; the
runner stays oblivious to either.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Iterator
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.orm import Session

from aeo.orchestrate.driver import run_analyze
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    CrawlRow,
    RunRow,
    SimulationRow,
)
from aeo.simulate.models.judge import JudgeClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.analyze import (
    AnalyzeResult,
    CompetitorMention,
    QueryAnalysis,
)


def _fake_judge_factory():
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
                appearance_confidence=0.92,
                rank=1,
                citation_type="named_in_prose",
                context_snippet="Acme Plumbing serves Denver",
                context_accuracy="accurate",
                sentiment="positive",
                competitors_mentioned=[
                    CompetitorMention(
                        name="Joe's Plumbing", url=None, rank=2, context_snippet=""
                    )
                ],
                hallucinations=[],
                judge_reasoning="appeared",
                judge_model="claude-sonnet-4-6",
                judge_cost_usd=Decimal("0.005"),
            ),
            Decimal("0.005"),
            1000,
            200,
        )
    )
    return client


@pytest.fixture
def seeded(in_memory_db: Session) -> Iterator[tuple[Session, str]]:
    biz = BusinessRow(
        domain="acme-plumbing.com",
        name="Acme Plumbing",
        vertical="plumbing",
        city="Denver",
        state="CO",
        phone="555-1234",
        address="123 Main St, Denver, CO 80203",
    )
    in_memory_db.add(biz)
    in_memory_db.flush()
    run_id = "driver-test-run"
    in_memory_db.add(RunRow(id=run_id, business_id=biz.id))
    in_memory_db.add(
        CrawlRow(
            run_id=run_id,
            snapshot_path="/tmp/none",
            pages_crawled=1,
            crawl_duration_ms=10,
            metadata_json={
                "domain": biz.domain,
                "pages_attempted": 1,
                "business_facts": {"phone": "555-1234"},
            },
        )
    )
    # One simulation row so the runner has work to do.
    in_memory_db.add(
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
    in_memory_db.flush()
    yield in_memory_db, run_id


@pytest.fixture(autouse=True)
def _bind_session(monkeypatch: pytest.MonkeyPatch, seeded: tuple[Session, str]) -> None:
    """Make `get_session()` yield the pytest in-memory session."""
    session, _ = seeded

    class _Ctx:
        def __enter__(self_inner) -> Session:
            return session

        def __exit__(self_inner, *_exc: object) -> None:
            return None

    monkeypatch.setattr("aeo.analyze.runner.get_session", lambda: _Ctx())


@pytest.mark.asyncio
async def test_run_analyze_returns_run_id_and_result(seeded: tuple[Session, str]) -> None:
    session, run_id = seeded
    returned_id, result = await run_analyze(
        run_id=run_id, judge_sample_rate=1.0, judge_client_factory=_fake_judge_factory
    )
    assert returned_id == run_id
    assert isinstance(result, AnalyzeResult)
    assert result.run_id == run_id
    assert result.n_judged == 1
    assert session.query(AnalysisRow).count() == 1


@pytest.mark.asyncio
async def test_run_analyze_updates_run_row_cost_total(
    seeded: tuple[Session, str],
) -> None:
    session, run_id = seeded
    await run_analyze(
        run_id=run_id, judge_sample_rate=1.0, judge_client_factory=_fake_judge_factory
    )
    run = session.get(RunRow, run_id)
    assert run is not None
    # SimulationRow cost (0.001) + judge cost (0.005) = 0.006
    assert run.cost_total_usd == Decimal("0.006")


@pytest.mark.asyncio
async def test_run_analyze_dry_run_does_no_work(seeded: tuple[Session, str]) -> None:
    session, run_id = seeded
    _, result = await run_analyze(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        dry_run=True,
    )
    assert result.n_judged == 0
    assert result.n_heuristic_only == 0
    assert result.judge_cost_usd == Decimal("0")
    assert session.query(AnalysisRow).count() == 0


@pytest.mark.asyncio
async def test_run_analyze_zero_sample_does_not_call_factory(
    seeded: tuple[Session, str],
) -> None:
    """No judging requested → driver doesn't even build a JudgeClient."""
    session, run_id = seeded
    calls = {"count": 0}

    def _counting_factory():
        calls["count"] += 1
        return _fake_judge_factory()

    _, result = await run_analyze(
        run_id=run_id,
        judge_sample_rate=0.0,
        judge_client_factory=_counting_factory,
    )
    assert calls["count"] == 0
    assert result.n_heuristic_only == 1
    assert session.query(AnalysisRow).count() == 1
