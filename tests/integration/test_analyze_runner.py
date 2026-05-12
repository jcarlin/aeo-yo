"""Runner: matcher + sampled judge + persist for one run.

Deterministic judge sampling: with `judge_sample_rate=0.5` and a fixed run_id,
the same subset of simulations should always get the LLM verdict, and the rest
should fall back to heuristic-only `judge_model="none"` rows.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Iterator
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.orm import Session

from aeo.analyze.runner import run_analyze_for_run
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    CrawlRow,
    HallucinationRow,
    RunRow,
    SimulationRow,
)
from aeo.simulate.models.judge import JudgeClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.analyze import (
    CompetitorMention,
    Hallucination,
    QueryAnalysis,
)


_FIXED_RUN_ID = "phase-4-runner-fixture"


def _sim(
    run_id: str,
    business_id: int,
    *,
    query_hash: str,
    model_id: str,
    response_text: str,
) -> SimulationRow:
    return SimulationRow(
        run_id=run_id,
        business_id=business_id,
        query="best plumber denver",
        query_hash=query_hash,
        query_shape="direct",
        model_id=model_id,
        provider="anthropic",
        response_text=response_text,
        grounded=True,
        input_tokens=200,
        output_tokens=200,
        cost_usd=Decimal("0.001"),
        latency_ms=500,
        raw_response_path="",
        run_at=datetime.now(UTC),
    )


@pytest.fixture
def seeded(in_memory_db: Session) -> Iterator[tuple[Session, int]]:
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
    in_memory_db.add(RunRow(id=_FIXED_RUN_ID, business_id=biz.id))
    in_memory_db.add(
        CrawlRow(
            run_id=_FIXED_RUN_ID,
            snapshot_path="/tmp/none",
            pages_crawled=1,
            crawl_duration_ms=100,
            metadata_json={
                "domain": "acme-plumbing.com",
                "pages_attempted": 1,
                # Planted hallucination: ground truth phone disagrees with the
                # value the LLM (will) state in one of the response_text bodies.
                "business_facts": {"phone": "555-1234"},
            },
        )
    )
    in_memory_db.flush()

    # 3 simulations × 2 models = 6 sim rows.
    seeds = [
        ("qh1", "claude-sonnet-4-6", "Acme Plumbing serves Denver. Call them at 555-1234."),
        ("qh1", "gpt-5", "Try Acme Plumbing in Denver."),
        ("qh2", "claude-sonnet-4-6", "Joe's Plumbing might be a better fit."),
        ("qh2", "gpt-5", "Several plumbers serve Denver."),
        # qh3 contains the planted hallucination.
        ("qh3", "claude-sonnet-4-6", "Acme Plumbing — call them at 555-0000."),
        ("qh3", "gpt-5", "Acme Plumbing — their number is 555-9999."),
    ]
    for qh, model_id, text in seeds:
        in_memory_db.add(_sim(_FIXED_RUN_ID, biz.id, query_hash=qh, model_id=model_id, response_text=text))
    in_memory_db.flush()

    yield in_memory_db, biz.id


def _judge_qa() -> QueryAnalysis:
    """Canned QA the fake judge returns for every call."""
    return QueryAnalysis(
        appeared=True,
        appearance_confidence=0.92,
        rank=1,
        citation_type="named_in_prose",
        context_snippet="Acme Plumbing serves Denver",
        context_accuracy="accurate",
        sentiment="positive",
        competitors_mentioned=[
            CompetitorMention(name="Joe's Plumbing", url=None, rank=2, context_snippet="")
        ],
        hallucinations=[],
        judge_reasoning="appeared in prose",
        judge_model="claude-sonnet-4-6",
        judge_cost_usd=Decimal("0.005"),
    )


def _fake_judge_client_factory():
    """Build a JudgeClient with `.judge` replaced by an AsyncMock."""
    spec = ModelSpec(
        provider="anthropic",
        api_model_id="claude-sonnet-4-6",
        cost_input_per_mtok=Decimal("3.00"),
        cost_output_per_mtok=Decimal("15.00"),
        grounding="web_search",
    )
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=spec)
    client.judge = AsyncMock(  # type: ignore[method-assign]
        return_value=(_judge_qa(), Decimal("0.005"), 1000, 200)
    )
    return client


@pytest.mark.asyncio
async def test_run_analyze_full_sample_judges_every_simulation(
    seeded: tuple[Session, int],
) -> None:
    session, _ = seeded
    result = await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_client_factory,
        session_factory=lambda: _NullCtx(session),
    )
    assert result.n_judged == 6
    assert result.n_heuristic_only == 0
    assert len(result.analyses) == 6
    assert result.judge_cost_usd == Decimal("0.030")  # 6 * 0.005

    # One AnalysisRow per simulation.
    assert session.query(AnalysisRow).count() == 6


@pytest.mark.asyncio
async def test_run_analyze_zero_sample_falls_back_to_heuristic_only(
    seeded: tuple[Session, int],
) -> None:
    session, _ = seeded
    factory_calls = {"count": 0}

    def _counting_factory():
        factory_calls["count"] += 1
        return _fake_judge_client_factory()

    result = await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=0.0,
        judge_client_factory=_counting_factory,
        session_factory=lambda: _NullCtx(session),
    )
    assert result.n_judged == 0
    assert result.n_heuristic_only == 6
    assert result.judge_cost_usd == Decimal("0")

    # Every analysis row should have judge_model="none".
    rows = session.query(AnalysisRow).all()
    assert {r.judge_model for r in rows} == {"none"}
    assert {r.judge_cost_usd for r in rows} == {Decimal("0")}


@pytest.mark.asyncio
async def test_run_analyze_half_sample_is_deterministic(
    seeded: tuple[Session, int],
) -> None:
    session, _ = seeded
    first = await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=0.5,
        judge_client_factory=_fake_judge_client_factory,
        session_factory=lambda: _NullCtx(session),
    )
    judged_first = first.n_judged

    # Sanity bracket: a 0.5 sample over 6 sims should land in (0, 6).
    assert 0 < judged_first < 6

    # Re-run the same run_id with the same sample rate: identical split.
    second = await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=0.5,
        judge_client_factory=_fake_judge_client_factory,
        session_factory=lambda: _NullCtx(session),
    )
    assert second.n_judged == judged_first


@pytest.mark.asyncio
async def test_run_analyze_emits_deterministic_phone_hallucinations(
    seeded: tuple[Session, int],
) -> None:
    """qh3 simulations claim a phone that disagrees with ground truth — the
    deterministic detector must surface both as Hallucinations regardless of
    whether the judge was sampled."""
    session, _ = seeded
    await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=0.0,
        judge_client_factory=None,
        session_factory=lambda: _NullCtx(session),
    )
    phone_halls = (
        session.query(HallucinationRow).filter_by(claim_type="phone").all()
    )
    claims = {h.llm_claim for h in phone_halls}
    # Two distinct hallucinated phones across the two qh3 simulations.
    assert any("5550000" in c.replace("-", "").replace(" ", "") for c in claims)
    assert any("5559999" in c.replace("-", "").replace(" ", "") for c in claims)


@pytest.mark.asyncio
async def test_run_analyze_rerun_is_idempotent(seeded: tuple[Session, int]) -> None:
    session, _ = seeded
    await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_client_factory,
        session_factory=lambda: _NullCtx(session),
    )
    first = session.query(AnalysisRow).count()
    await run_analyze_for_run(
        run_id=_FIXED_RUN_ID,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_client_factory,
        session_factory=lambda: _NullCtx(session),
    )
    second = session.query(AnalysisRow).count()
    assert first == second


class _NullCtx:
    """Context manager that yields a pre-built session without closing it.

    The in_memory_db fixture owns the session lifecycle; we just pass through.
    """

    def __init__(self, session: Session):
        self.session = session

    def __enter__(self) -> Session:
        return self.session

    def __exit__(self, *_exc: object) -> None:
        return None
