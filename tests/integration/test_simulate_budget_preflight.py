"""When projected cost > cap, runner aborts BEFORE any HTTP call."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from aeo.observe.budget import BudgetCap, BudgetExceeded
from aeo.simulate.runner import run_simulate


async def test_run_aborts_on_run_cap_breach_before_any_http(
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    fake_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The per-run cap is set absurdly low; runner must raise before calling .query."""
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
    vertical = tmp_vertical_yaml(templates={"direct": ["a {city}", "b {city}"]})
    fake_client.query = AsyncMock(side_effect=AssertionError("MUST NOT CALL"))

    with pytest.raises(BudgetExceeded) as exc:
        await run_simulate(
            run_id="r-budget-int-1",
            business_id=1,
            business=make_business(),
            vertical_path=vertical,
            clients=[fake_client],
            session=in_memory_db,
        )
    assert exc.value.kind == "run"
    fake_client.query.assert_not_awaited()


async def test_run_aborts_on_daily_cap_breach(
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    fake_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Daily cap also short-circuits before any HTTP."""
    monkeypatch.setattr(
        "aeo.simulate.runner.BudgetCap.from_settings",
        classmethod(
            lambda cls: BudgetCap(
                per_run_usd=Decimal("1000"),
                per_batch_usd=Decimal("1000"),
                daily_usd=Decimal("0.0000001"),
            )
        ),
    )
    vertical = tmp_vertical_yaml(templates={"direct": ["a {city}"]})
    fake_client.query = AsyncMock(side_effect=AssertionError("MUST NOT CALL"))

    with pytest.raises(BudgetExceeded) as exc:
        await run_simulate(
            run_id="r-daily-1",
            business_id=1,
            business=make_business(),
            vertical_path=vertical,
            clients=[fake_client],
            session=in_memory_db,
        )
    assert exc.value.kind == "daily"
    fake_client.query.assert_not_awaited()
