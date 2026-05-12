"""Re-run idempotency for analyze persist (delete-and-reinsert).

`persist_analyses` deletes prior AnalysisRows for the run (cascade clears
CompetitorMentionRow + HallucinationRow children) then inserts fresh rows.
Two consecutive calls must yield the same row counts with no orphans.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Iterator

import pytest
from sqlalchemy.orm import Session

from aeo.analyze.persist import persist_analyses
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    CompetitorMentionRow,
    HallucinationRow,
    RunRow,
    SimulationRow,
)
from aeo.types.analyze import (
    CompetitorMention,
    Hallucination,
    QueryAnalysis,
)
from aeo.types.business import BusinessProfile, Location


def _analysis(
    *,
    competitors: int = 1,
    hallucinations: int = 1,
) -> QueryAnalysis:
    return QueryAnalysis(
        appeared=True,
        appearance_confidence=0.85,
        rank=1,
        citation_type="named_in_prose",
        context_snippet="Acme is great",
        context_accuracy="accurate",
        sentiment="positive",
        competitors_mentioned=[
            CompetitorMention(
                name=f"Competitor {i}",
                url=f"https://comp{i}.com",
                rank=i + 2,
                context_snippet=f"also serves Denver",
            )
            for i in range(competitors)
        ],
        hallucinations=[
            Hallucination(
                claim_type="phone",
                llm_claim=f"555-{i:04d}",
                ground_truth="555-1234",
                severity="high",
            )
            for i in range(hallucinations)
        ],
        judge_reasoning="appeared first",
        judge_model="claude-sonnet-4-6",
        judge_cost_usd=Decimal("0.002"),
    )


@pytest.fixture
def seeded_run(in_memory_db: Session) -> Iterator[tuple[Session, str, list[int], BusinessProfile]]:
    biz_row = BusinessRow(
        domain="acme-plumbing.com",
        name="Acme Plumbing",
        vertical="plumbing",
        city="Denver",
    )
    in_memory_db.add(biz_row)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="r-persist", business_id=biz_row.id))
    in_memory_db.flush()

    sim_ids = []
    for i in range(3):
        sim = SimulationRow(
            run_id="r-persist",
            business_id=biz_row.id,
            query=f"q-{i}",
            query_hash=f"h{i}",
            query_shape="direct",
            model_id="claude-sonnet-4-6",
            provider="anthropic",
            response_text="ok",
            grounded=True,
            cost_usd=Decimal("0.001"),
        )
        in_memory_db.add(sim)
        in_memory_db.flush()
        sim_ids.append(sim.id)

    business = BusinessProfile(
        domain="acme-plumbing.com",
        name="Acme Plumbing",
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
    )
    yield in_memory_db, "r-persist", sim_ids, business


def _counts(session: Session) -> dict[str, int]:
    return {
        "analyses": session.query(AnalysisRow).count(),
        "competitors": session.query(CompetitorMentionRow).count(),
        "hallucinations": session.query(HallucinationRow).count(),
    }


def test_persist_creates_rows_with_cascade(
    seeded_run: tuple[Session, str, list[int], BusinessProfile],
) -> None:
    session, run_id, sim_ids, business = seeded_run
    analyses = [_analysis(competitors=2, hallucinations=1) for _ in sim_ids]
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=analyses,
        simulation_ids=sim_ids,
        business=business,
    )
    counts = _counts(session)
    assert counts["analyses"] == 3
    assert counts["competitors"] == 6  # 3 analyses × 2 competitors
    assert counts["hallucinations"] == 3


def test_persist_writes_vertical_and_city_onto_competitor_rows(
    seeded_run: tuple[Session, str, list[int], BusinessProfile],
) -> None:
    session, run_id, sim_ids, business = seeded_run
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=[_analysis(competitors=1)],
        simulation_ids=[sim_ids[0]],
        business=business,
    )
    row = session.query(CompetitorMentionRow).one()
    assert row.vertical == "plumbing"
    assert row.city == "Denver"


def test_persist_is_idempotent_on_rerun(
    seeded_run: tuple[Session, str, list[int], BusinessProfile],
) -> None:
    session, run_id, sim_ids, business = seeded_run
    analyses = [_analysis(competitors=2, hallucinations=1) for _ in sim_ids]

    # First persist
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=analyses,
        simulation_ids=sim_ids,
        business=business,
    )
    first = _counts(session)

    # Second persist with the same data
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=analyses,
        simulation_ids=sim_ids,
        business=business,
    )
    second = _counts(session)
    assert first == second, f"row counts changed between persists: {first} vs {second}"


def test_persist_drops_orphans_when_second_run_has_fewer_analyses(
    seeded_run: tuple[Session, str, list[int], BusinessProfile],
) -> None:
    session, run_id, sim_ids, business = seeded_run

    # First persist: all 3 analyses
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=[_analysis() for _ in sim_ids],
        simulation_ids=sim_ids,
        business=business,
    )
    assert _counts(session)["analyses"] == 3

    # Second persist: only one analysis
    persist_analyses(
        session=session,
        run_id=run_id,
        analyses=[_analysis()],
        simulation_ids=[sim_ids[0]],
        business=business,
    )
    counts = _counts(session)
    assert counts["analyses"] == 1
    # Cascade dropped competitor + hallucination rows for the two removed analyses.
    assert counts["competitors"] == 1
    assert counts["hallucinations"] == 1


def test_persist_only_touches_target_run(
    in_memory_db: Session,
    seeded_run: tuple[Session, str, list[int], BusinessProfile],
) -> None:
    """Re-running analyze for run A must not delete run B's analyses."""
    session, run_id_a, sim_ids_a, business = seeded_run

    # Build a sibling run B with one simulation + analysis.
    run_b = RunRow(id="r-other", business_id=sim_ids_a and session.query(BusinessRow).first().id)
    session.add(run_b)
    session.flush()
    sim_b = SimulationRow(
        run_id="r-other",
        business_id=session.query(BusinessRow).first().id,
        query="q",
        query_hash="b1",
        query_shape="direct",
        model_id="claude-sonnet-4-6",
        provider="anthropic",
        response_text="ok",
        grounded=True,
        cost_usd=Decimal("0.001"),
    )
    session.add(sim_b)
    session.flush()
    persist_analyses(
        session=session,
        run_id="r-other",
        analyses=[_analysis()],
        simulation_ids=[sim_b.id],
        business=business,
    )
    assert _counts(session)["analyses"] == 1

    # Now persist for run A — must not touch run B's analysis.
    persist_analyses(
        session=session,
        run_id=run_id_a,
        analyses=[_analysis() for _ in sim_ids_a],
        simulation_ids=sim_ids_a,
        business=business,
    )
    counts_after_a = _counts(session)
    assert counts_after_a["analyses"] == 4  # 1 from run B + 3 from run A
