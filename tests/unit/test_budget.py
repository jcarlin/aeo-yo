"""Tests for budget caps and pre-flight estimation."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from aeo.observe.budget import (
    BudgetCap,
    BudgetExceeded,
    check_batch_cap,
    check_daily_cap,
    check_run_cap,
    estimate_simple,
)
from aeo.persist.models import BusinessRow, RunRow, SimulationRow


def _seed_simulation(session: Session, *, run_id: str, cost: Decimal) -> None:
    biz = BusinessRow(domain=f"{run_id}.test", name="t", vertical="plumbing", city="Denver")
    session.add(biz)
    session.flush()
    session.add(RunRow(id=run_id, business_id=biz.id))
    session.flush()
    session.add(
        SimulationRow(
            run_id=run_id,
            business_id=biz.id,
            query="q",
            query_hash="h",
            query_shape="direct",
            model_id="m1",
            provider="anthropic",
            response_text="",
            citations_json=[],
            grounded=True,
            cost_usd=cost,
            raw_response_path="/tmp/x",
            run_at=datetime.now(UTC),
        )
    )
    session.flush()


def test_estimate_simple_per_model() -> None:
    models = {
        "claude-opus-4-7": (Decimal("15.00"), Decimal("75.00")),
        "gpt-5": (Decimal("5.00"), Decimal("25.00")),
    }
    est = estimate_simple(
        query_count=40,
        models=models,
        avg_input_tokens=1000,
        avg_output_tokens=500,
    )
    # claude: 40 * (1000/1M*15 + 500/1M*75) = 40 * (0.015 + 0.0375) = 40 * 0.0525 = 2.10
    # gpt:    40 * (1000/1M*5  + 500/1M*25) = 40 * (0.005 + 0.0125) = 40 * 0.0175 = 0.70
    assert est.per_model["claude-opus-4-7"] == Decimal("2.1000")
    assert est.per_model["gpt-5"] == Decimal("0.7000")
    assert est.total_usd == Decimal("2.8000")
    assert est.query_count == 40
    assert est.model_count == 2


def test_check_run_cap_ok(in_memory_db: Session) -> None:
    _seed_simulation(in_memory_db, run_id="r1", cost=Decimal("0.10"))
    cap = BudgetCap(
        per_run_usd=Decimal("1.00"), per_batch_usd=Decimal("100"), daily_usd=Decimal("100")
    )
    # 0.10 + 0.50 < 1.00 — no raise
    check_run_cap(in_memory_db, run_id="r1", projected_additional_usd=Decimal("0.50"), cap=cap)


def test_check_run_cap_raises_when_exceeded(in_memory_db: Session) -> None:
    _seed_simulation(in_memory_db, run_id="r1", cost=Decimal("0.80"))
    cap = BudgetCap(
        per_run_usd=Decimal("1.00"), per_batch_usd=Decimal("100"), daily_usd=Decimal("100")
    )
    with pytest.raises(BudgetExceeded) as exc_info:
        check_run_cap(in_memory_db, run_id="r1", projected_additional_usd=Decimal("0.30"), cap=cap)
    assert exc_info.value.kind == "run"


def test_check_daily_cap_aggregates_across_runs(in_memory_db: Session) -> None:
    _seed_simulation(in_memory_db, run_id="r1", cost=Decimal("3.00"))
    _seed_simulation(in_memory_db, run_id="r2", cost=Decimal("2.00"))
    cap = BudgetCap(
        per_run_usd=Decimal("100"), per_batch_usd=Decimal("100"), daily_usd=Decimal("5.50")
    )
    # today already spent: 5.00; projected 1.00 → 6.00 > 5.50
    with pytest.raises(BudgetExceeded):
        check_daily_cap(in_memory_db, projected_additional_usd=Decimal("1.00"), cap=cap)


def test_check_batch_cap() -> None:
    cap = BudgetCap(
        per_run_usd=Decimal("100"), per_batch_usd=Decimal("10"), daily_usd=Decimal("100")
    )
    check_batch_cap(
        batch_total_so_far_usd=Decimal("8"), projected_additional_usd=Decimal("1"), cap=cap
    )
    with pytest.raises(BudgetExceeded):
        check_batch_cap(
            batch_total_so_far_usd=Decimal("8"), projected_additional_usd=Decimal("3"), cap=cap
        )


def test_budget_cap_from_settings() -> None:
    cap = BudgetCap.from_settings()
    assert isinstance(cap.per_run_usd, Decimal)
    assert cap.per_run_usd > Decimal("0")
