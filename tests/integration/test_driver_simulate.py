"""Driver tests for `aeo.orchestrate.driver.run_simulate`."""

from __future__ import annotations

import pytest

from aeo.orchestrate.driver import run_simulate as driver_run_simulate
from aeo.persist.models import BusinessRow, SimulationRow
from aeo.simulate.exceptions import (
    BusinessNotFoundError,
    NoUsableLLMClientsError,
    VerticalConfigError,
)


def _wipe_keys_except(monkeypatch: pytest.MonkeyPatch, *kept: str) -> None:
    for v in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PERPLEXITY_API_KEY", "GOOGLE_API_KEY"):
        if v in kept:
            monkeypatch.setenv(v, "sk-test")
        else:
            monkeypatch.setenv(v, "")


async def test_run_simulate_requires_exactly_one_of_url_or_domain() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        await driver_run_simulate(vertical="plumbing", city="Denver")
    with pytest.raises(ValueError, match="exactly one"):
        await driver_run_simulate(
            url="https://x.example/", domain="x.example", vertical="plumbing", city="Denver"
        )


async def test_run_simulate_domain_unknown_raises_business_not_found(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    with pytest.raises(BusinessNotFoundError):
        await driver_run_simulate(
            domain="nobody-here.example",
            vertical="plumbing",
            city="Denver",
        )


async def test_run_simulate_no_usable_clients(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch)  # all wiped
    with pytest.raises(NoUsableLLMClientsError):
        await driver_run_simulate(
            domain="x.example",
            vertical="plumbing",
            city="Denver",
        )


async def test_run_simulate_missing_vertical_yaml(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.commit()

    with pytest.raises(VerticalConfigError):
        await driver_run_simulate(
            domain="x.example",
            vertical="not-a-real-vertical-xyz",
            city="Denver",
        )


async def test_run_simulate_cached_domain_dry_run(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    biz = BusinessRow(domain="acme.example", name="Acme", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.commit()

    run_id, result = await driver_run_simulate(
        domain="acme.example",
        vertical="plumbing",
        city="Denver",
        dry_run=True,
        yes=True,
    )
    assert result.dry_run is True
    assert result.queries_planned > 0
    assert run_id  # uuid hex
    # No DB rows on dry run.
    assert in_memory_db.query(SimulationRow).count() == 0


async def test_run_simulate_cached_domain_persists_rows(
    in_memory_db,
    tmp_data_dir,
    monkeypatch: pytest.MonkeyPatch,
    fake_client,
) -> None:
    """Live cached-domain run persists SimulationRow per (query, model)."""
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    biz = BusinessRow(domain="acme.example", name="Acme", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.commit()

    # Substitute the build_clients factory with one that returns fake_client.
    import aeo.orchestrate.driver as driver_mod

    monkeypatch.setattr(driver_mod, "build_clients", lambda *a, **kw: [fake_client])

    run_id, result = await driver_run_simulate(
        domain="acme.example",
        vertical="plumbing",
        city="Denver",
        force=True,  # skip budget cap
    )
    assert result.dry_run is False
    rows = in_memory_db.query(SimulationRow).all()
    assert len(rows) > 0
    assert all(r.run_id == run_id for r in rows)
