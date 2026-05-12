"""Cross-model confidence aggregation.

Joins AnalysisRow ↔ SimulationRow by query_hash and rolls up appeared verdicts
into per-query agreement / confidence / disagreement_flag.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Iterator

import pytest
from sqlalchemy.orm import Session

from aeo.analyze.confidence import aggregate_run_confidence
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    RunRow,
    SimulationRow,
)
from aeo.types.analyze import QueryConfidence


@pytest.fixture
def seeded(in_memory_db: Session) -> Iterator[tuple[Session, str, int]]:
    """Seed: one run with three (query_hash, model) simulations and their analyses.

    For QH 'q1': appeared=[True, True, False] across 3 models → confidence=medium.
    For QH 'q2': appeared=[True, True, True] across 3 models → confidence=high.
    For QH 'q3': appeared=[False, False] across 2 models → confidence=high.
    """
    session = in_memory_db
    biz = BusinessRow(domain="acme-plumbing.com", name="Acme", vertical="plumbing", city="Denver")
    session.add(biz)
    session.flush()
    run = RunRow(id="r1", business_id=biz.id)
    session.add(run)
    session.flush()

    seeds = [
        ("q1", "best plumber denver", "claude-sonnet-4-6", True),
        ("q1", "best plumber denver", "gpt-5", True),
        ("q1", "best plumber denver", "gemini-2-5", False),
        ("q2", "plumber denver reviews", "claude-sonnet-4-6", True),
        ("q2", "plumber denver reviews", "gpt-5", True),
        ("q2", "plumber denver reviews", "gemini-2-5", True),
        ("q3", "another query", "claude-sonnet-4-6", False),
        ("q3", "another query", "gpt-5", False),
    ]
    for query_hash, query_text, model_id, appeared in seeds:
        sim = SimulationRow(
            run_id="r1",
            business_id=biz.id,
            query=query_text,
            query_hash=query_hash,
            query_shape="direct",
            model_id=model_id,
            provider="anthropic",
            response_text="ok",
            grounded=True,
            cost_usd=Decimal("0.001"),
        )
        session.add(sim)
        session.flush()
        session.add(
            AnalysisRow(
                simulation_id=sim.id,
                appeared=appeared,
                appearance_confidence=0.9 if appeared else 0.05,
                citation_type="named_in_prose" if appeared else "none",
                context_accuracy="not_applicable",
                sentiment="neutral",
                judge_model="claude-sonnet-4-6",
                judge_cost_usd=Decimal("0.002"),
            )
        )
    session.flush()
    yield session, "r1", biz.id


def test_aggregate_returns_one_row_per_query_hash(seeded: tuple[Session, str, int]) -> None:
    session, run_id, _ = seeded
    rows = aggregate_run_confidence(session, run_id)
    assert {r.query_hash for r in rows} == {"q1", "q2", "q3"}


def test_aggregate_q1_split_three_models_two_appeared(
    seeded: tuple[Session, str, int],
) -> None:
    session, run_id, biz_id = seeded
    by_hash = {r.query_hash: r for r in aggregate_run_confidence(session, run_id)}
    q1 = by_hash["q1"]
    assert isinstance(q1, QueryConfidence)
    assert q1.business_id == biz_id
    assert q1.n_models == 3
    assert q1.n_appeared == 2
    assert q1.confidence == "medium"
    assert q1.disagreement_flag is True
    assert 0.6 <= q1.agreement <= 0.7  # 2/3 == 0.667


def test_aggregate_q2_unanimous_appeared(seeded: tuple[Session, str, int]) -> None:
    session, run_id, _ = seeded
    by_hash = {r.query_hash: r for r in aggregate_run_confidence(session, run_id)}
    q2 = by_hash["q2"]
    assert q2.n_models == 3
    assert q2.n_appeared == 3
    assert q2.confidence == "high"
    assert q2.disagreement_flag is False
    assert q2.agreement == 1.0


def test_aggregate_q3_unanimous_not_appeared(seeded: tuple[Session, str, int]) -> None:
    session, run_id, _ = seeded
    by_hash = {r.query_hash: r for r in aggregate_run_confidence(session, run_id)}
    q3 = by_hash["q3"]
    assert q3.n_models == 2
    assert q3.n_appeared == 0
    assert q3.confidence == "high"  # unanimous "not appeared" is still high
    assert q3.disagreement_flag is False
    assert q3.agreement == 1.0


def test_aggregate_empty_run_returns_empty_list(in_memory_db: Session) -> None:
    biz = BusinessRow(domain="x.com", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="empty-run", business_id=biz.id))
    in_memory_db.flush()
    assert aggregate_run_confidence(in_memory_db, "empty-run") == []
