"""Unit tests for the concurrent runner (dry-run, budget abort, error collection)."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from aeo.observe.budget import BudgetCap, BudgetExceeded
from aeo.persist.models import SimulationRow
from aeo.simulate.runner import RunSimulateResult, run_simulate


async def test_run_simulate_dry_run_makes_zero_calls(
    fake_client,
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
) -> None:
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}", "b {city}"]})
    business = make_business()
    fake_client.query = AsyncMock(side_effect=AssertionError("dry-run must not call!"))

    result = await run_simulate(
        run_id="r-dry-1",
        business_id=1,
        business=business,
        vertical_path=yaml,
        clients=[fake_client],
        session=in_memory_db,
        dry_run=True,
        yes=True,
    )

    fake_client.query.assert_not_awaited()
    assert isinstance(result, RunSimulateResult)
    assert result.dry_run is True
    assert result.queries_planned == 2
    assert result.projected_cost_usd > Decimal("0")
    assert result.simulations == []
    # No DB rows written on dry-run.
    assert in_memory_db.query(SimulationRow).count() == 0


async def test_run_simulate_aborts_on_run_cap_breach(
    fake_client,
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "aeo.simulate.runner.BudgetCap.from_settings",
        classmethod(
            lambda cls: BudgetCap(
                per_run_usd=Decimal("0.0000001"),
                per_batch_usd=Decimal("1"),
                daily_usd=Decimal("1000"),
            )
        ),
    )
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}", "b {city}"]})
    fake_client.query = AsyncMock(side_effect=AssertionError("must not call!"))

    with pytest.raises(BudgetExceeded) as exc:
        await run_simulate(
            run_id="r-budget-1",
            business_id=1,
            business=make_business(),
            vertical_path=yaml,
            clients=[fake_client],
            session=in_memory_db,
        )
    assert exc.value.kind == "run"
    fake_client.query.assert_not_awaited()


async def test_run_simulate_force_overrides_budget(
    fake_client,
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--force skips budget caps; client is awaited."""
    # Seed the run row so update_run_cost_total can write back.
    from aeo.persist.models import BusinessRow, RunRow

    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="r-force-1", business_id=biz.id))
    in_memory_db.flush()

    monkeypatch.setattr(
        "aeo.simulate.runner.BudgetCap.from_settings",
        classmethod(
            lambda cls: BudgetCap(
                per_run_usd=Decimal("0.0000001"),
                per_batch_usd=Decimal("1"),
                daily_usd=Decimal("1000"),
            )
        ),
    )
    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}"]})

    result = await run_simulate(
        run_id="r-force-1",
        business_id=biz.id,
        business=make_business(),
        vertical_path=yaml,
        clients=[fake_client],
        session=in_memory_db,
        force=True,
    )
    assert result.dry_run is False
    assert len(result.simulations) == 1
    assert in_memory_db.query(SimulationRow).count() == 1


async def test_run_simulate_collects_non_auth_errors(
    fake_client,
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
) -> None:
    """A generic exception from client.query is logged + collected; run continues."""
    from aeo.persist.models import BusinessRow, RunRow

    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="r-err-1", business_id=biz.id))
    in_memory_db.flush()

    yaml = tmp_vertical_yaml(templates={"direct": ["a {city}"]})
    fake_client.query = AsyncMock(side_effect=RuntimeError("transient"))

    result = await run_simulate(
        run_id="r-err-1",
        business_id=biz.id,
        business=make_business(),
        vertical_path=yaml,
        clients=[fake_client],
        session=in_memory_db,
        force=True,
    )
    assert result.simulations == []
    assert len(result.errors) == 1
    assert result.errors[0]["error"] == "transient"
