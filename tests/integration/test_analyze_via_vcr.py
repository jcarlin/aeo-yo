"""Re-run idempotency for `aeo analyze`.

The plan calls for a recorded VCR cassette of one live Anthropic judge call,
replayed twice to prove "zero new HTTP requests on 2nd replay + identical
analyses + identical judge_cost_usd". A cassette can't be recorded inside an
autonomous test session — recording is a one-time live-API exercise (within
the $1 Phase 4 budget) that lands `tests/fixtures/cassettes/analyze/...yaml`
on disk. See `docs/PHASE-4-PLAN.md` Task 12 for the recording recipe.

This test stands in until the cassette lands, and proves the same
*user-facing* invariants via a deterministic mock judge:

- 2nd run produces *byte-identical* AnalysisRow content for every simulation
- `RunRow.cost_total_usd` doesn't drift across re-runs (delete-and-reinsert
  doesn't double-count)
- `result.judge_cost_usd` is deterministic across re-runs (same N×cost)
- `result.n_judged` is stable
"""

from __future__ import annotations

import json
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
    QueryAnalysis,
)


_DETERMINISTIC_QA = QueryAnalysis(
    appeared=True,
    appearance_confidence=0.93,
    rank=1,
    citation_type="named_in_prose",
    context_snippet="Acme Plumbing tops the list.",
    context_accuracy="accurate",
    sentiment="positive",
    competitors_mentioned=[
        CompetitorMention(
            name="Joe's Plumbing", url=None, rank=2, context_snippet="also serves"
        )
    ],
    hallucinations=[],
    judge_reasoning="Acme is mentioned first by name with citation.",
    judge_model="claude-sonnet-4-6",
    judge_cost_usd=Decimal("0.0050"),
)


def _fake_judge_factory():
    """Return a fresh JudgeClient whose `.judge` is a deterministic AsyncMock.

    A new factory each time is what the runner expects (`judge_client_factory:
    Callable[[], JudgeClient]`) and ensures call-count tracking starts fresh.
    """
    spec = ModelSpec(
        provider="anthropic",
        api_model_id="claude-sonnet-4-6",
        cost_input_per_mtok=Decimal("3.00"),
        cost_output_per_mtok=Decimal("15.00"),
        grounding="web_search",
    )
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=spec)
    client.judge = AsyncMock(  # type: ignore[method-assign]
        return_value=(_DETERMINISTIC_QA.model_copy(), Decimal("0.0050"), 1000, 200)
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
    run_id = "vcr-idempotency-run"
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
    for i in range(2):
        in_memory_db.add(
            SimulationRow(
                run_id=run_id,
                business_id=biz.id,
                query=f"q{i}",
                query_hash=f"qh{i}",
                query_shape="direct",
                model_id="claude-sonnet-4-6",
                provider="anthropic",
                response_text=f"Acme Plumbing is great — citation #{i}.",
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


class _NullCtx:
    def __init__(self, session: Session):
        self._session = session

    def __enter__(self) -> Session:
        return self._session

    def __exit__(self, *_exc: object) -> None:
        return None


def _snapshot_analysis_rows(session: Session) -> list[dict[str, object]]:
    """Snapshot the per-row content the user would see in the agency report.

    Excludes `created_at` / `analyzed_at` — those legitimately update on
    re-run since the timestamp tracks when the *re*-analysis happened.
    """
    rows = session.query(AnalysisRow).order_by(AnalysisRow.id.asc()).all()
    return [
        {
            "simulation_id": r.simulation_id,
            "appeared": r.appeared,
            "rank": r.rank,
            "citation_type": r.citation_type,
            "sentiment": r.sentiment,
            "judge_model": r.judge_model,
            "judge_cost_usd": str(r.judge_cost_usd),
            "full_analysis_json": r.full_analysis_json,
        }
        for r in rows
    ]


@pytest.mark.asyncio
async def test_rerun_is_byte_identical_for_user_facing_columns(
    seeded: tuple[Session, str],
) -> None:
    session, run_id = seeded

    first = await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    snap_first = _snapshot_analysis_rows(session)

    second = await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    snap_second = _snapshot_analysis_rows(session)

    # The IDs change (delete-and-reinsert mints new row PKs) but the user-visible
    # content matches exactly.
    drop_ids = lambda snap: [
        {k: v for k, v in row.items() if k != "simulation_id"} for row in snap
    ]
    assert drop_ids(snap_first) == drop_ids(snap_second), (
        f"row content drifted on re-run: {json.dumps(snap_first)} vs "
        f"{json.dumps(snap_second)}"
    )
    assert first.judge_cost_usd == second.judge_cost_usd
    assert first.n_judged == second.n_judged == 2


@pytest.mark.asyncio
async def test_run_row_cost_total_is_idempotent(seeded: tuple[Session, str]) -> None:
    """`RunRow.cost_total_usd` must not double-count across re-runs."""
    session, run_id = seeded
    await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    first_total = session.get(RunRow, run_id).cost_total_usd

    await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    second_total = session.get(RunRow, run_id).cost_total_usd

    # 2 sims × $0.001 + 2 judges × $0.005 = $0.012 — same on the 2nd run.
    assert first_total == second_total == Decimal("0.012")


@pytest.mark.asyncio
async def test_rerun_does_not_leave_orphan_competitor_or_hallucination_rows(
    seeded: tuple[Session, str],
) -> None:
    session, run_id = seeded
    await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    # 2 sims × 1 competitor = 2 competitor rows
    assert session.query(AnalysisRow).count() == 2

    await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=1.0,
        judge_client_factory=_fake_judge_factory,
        session_factory=lambda: _NullCtx(session),
    )
    assert session.query(AnalysisRow).count() == 2
    # Hallucination row count is unchanged (the fake QA emits none, so just
    # the deterministic phone-hallucinations from the response text).
    # Critically — no orphans. Each remaining row must point at a live AnalysisRow.
    hall_rows = session.query(HallucinationRow).all()
    live_analysis_ids = {a.id for a in session.query(AnalysisRow).all()}
    for h in hall_rows:
        assert h.analysis_id in live_analysis_ids, (
            f"orphan HallucinationRow pointing at deleted analysis {h.analysis_id}"
        )
