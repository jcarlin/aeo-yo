"""Tests for cost aggregation."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from aeo.observe.costs import (
    aggregate_daily_cost,
    aggregate_monthly_by_model,
    aggregate_monthly_by_vertical,
    aggregate_run_cost,
    log_spend,
)
from aeo.persist.models import (
    AnalysisRow,
    BusinessRow,
    RunRow,
    SimulationRow,
)


def _seed_run(session: Session, *, run_id: str = "run-1", vertical: str = "plumbing") -> int:
    biz = BusinessRow(
        domain=f"{run_id}.example.com",
        name="Test Biz",
        vertical=vertical,
        city="Denver",
    )
    session.add(biz)
    session.flush()
    run = RunRow(id=run_id, business_id=biz.id, workflow_status="completed")
    session.add(run)
    session.flush()
    return biz.id


def _add_simulation(
    session: Session,
    *,
    run_id: str,
    business_id: int,
    model_id: str,
    cost: Decimal,
    at: datetime | None = None,
) -> int:
    sim = SimulationRow(
        run_id=run_id,
        business_id=business_id,
        query="best plumber denver",
        query_hash="abcd1234",
        query_shape="direct",
        model_id=model_id,
        provider="anthropic",
        response_text="",
        citations_json=[],
        grounded=True,
        cost_usd=cost,
        raw_response_path=f"/tmp/{model_id}.json",
        run_at=at or datetime.now(UTC),
    )
    session.add(sim)
    session.flush()
    return sim.id


def _add_analysis(session: Session, *, simulation_id: int, cost: Decimal) -> None:
    a = AnalysisRow(
        simulation_id=simulation_id,
        appeared=True,
        appearance_confidence=0.9,
        citation_type="named_in_prose",
        context_accuracy="accurate",
        sentiment="positive",
        judge_model="claude-sonnet-4-6",
        judge_cost_usd=cost,
        judge_reasoning="ok",
    )
    session.add(a)


def test_aggregate_run_cost_sums_sims_and_judges(in_memory_db: Session) -> None:
    biz_id = _seed_run(in_memory_db, run_id="r1")
    sim1 = _add_simulation(
        in_memory_db, run_id="r1", business_id=biz_id, model_id="m1", cost=Decimal("0.10")
    )
    sim2 = _add_simulation(
        in_memory_db, run_id="r1", business_id=biz_id, model_id="m2", cost=Decimal("0.20")
    )
    _add_analysis(in_memory_db, simulation_id=sim1, cost=Decimal("0.05"))
    _add_analysis(in_memory_db, simulation_id=sim2, cost=Decimal("0.05"))
    in_memory_db.flush()

    total = aggregate_run_cost(in_memory_db, "r1")
    assert total == Decimal("0.40")


def test_aggregate_run_cost_zero_when_empty(in_memory_db: Session) -> None:
    _seed_run(in_memory_db, run_id="empty-run")
    assert aggregate_run_cost(in_memory_db, "empty-run") == Decimal("0")


def test_aggregate_daily_cost(in_memory_db: Session) -> None:
    biz_id = _seed_run(in_memory_db, run_id="r-today")
    now = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)
    yesterday = now - timedelta(days=1)
    _add_simulation(
        in_memory_db,
        run_id="r-today",
        business_id=biz_id,
        model_id="m1",
        cost=Decimal("1.50"),
        at=now,
    )
    _add_simulation(
        in_memory_db,
        run_id="r-today",
        business_id=biz_id,
        model_id="m1",
        cost=Decimal("99.00"),
        at=yesterday,
    )
    in_memory_db.flush()
    today = now.date().isoformat()
    assert aggregate_daily_cost(in_memory_db, today) == Decimal("1.50")


def test_aggregate_monthly_by_model(in_memory_db: Session) -> None:
    biz_id = _seed_run(in_memory_db, run_id="rm")
    month_start = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    _add_simulation(
        in_memory_db,
        run_id="rm",
        business_id=biz_id,
        model_id="claude-opus-4-7",
        cost=Decimal("1.00"),
        at=month_start,
    )
    _add_simulation(
        in_memory_db,
        run_id="rm",
        business_id=biz_id,
        model_id="claude-opus-4-7",
        cost=Decimal("2.00"),
        at=month_start,
    )
    _add_simulation(
        in_memory_db,
        run_id="rm",
        business_id=biz_id,
        model_id="gpt-5",
        cost=Decimal("0.50"),
        at=month_start,
    )
    in_memory_db.flush()
    by_model = aggregate_monthly_by_model(in_memory_db, "2026-05")
    assert by_model == {"claude-opus-4-7": Decimal("3.00"), "gpt-5": Decimal("0.50")}


def test_aggregate_monthly_by_vertical(in_memory_db: Session) -> None:
    biz1 = _seed_run(in_memory_db, run_id="rv1", vertical="plumbing")
    biz2 = _seed_run(in_memory_db, run_id="rv2", vertical="dentistry")
    at = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    _add_simulation(
        in_memory_db, run_id="rv1", business_id=biz1, model_id="m1", cost=Decimal("1.00"), at=at
    )
    _add_simulation(
        in_memory_db, run_id="rv2", business_id=biz2, model_id="m1", cost=Decimal("2.50"), at=at
    )
    in_memory_db.flush()
    by_v = aggregate_monthly_by_vertical(in_memory_db, "2026-05")
    assert by_v == {"plumbing": Decimal("1.00"), "dentistry": Decimal("2.50")}


def test_log_spend_appends_jsonl(tmp_data_dir: Path) -> None:
    log_spend(
        run_id="r1",
        kind="simulation",
        model_id="claude-opus-4-7",
        provider="anthropic",
        cost_usd=Decimal("0.123"),
        input_tokens=100,
        output_tokens=200,
    )
    log_spend(
        run_id="r1",
        kind="judge",
        model_id="claude-sonnet-4-6",
        provider="anthropic",
        cost_usd=Decimal("0.05"),
    )
    from aeo.paths import spend_log

    lines = spend_log().read_text().splitlines()
    assert len(lines) == 2
    rec1 = json.loads(lines[0])
    assert rec1["run_id"] == "r1"
    assert rec1["cost_usd"] == "0.123"
    assert rec1["kind"] == "simulation"
