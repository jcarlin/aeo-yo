"""Tests for SimulationRow persistence and run cost rollup."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from aeo.persist.models import BusinessRow, RunRow
from aeo.simulate.persist import persist_simulation, update_run_cost_total
from aeo.types.simulate import Citation, ModelResponse


def _seed_run(session: Session) -> tuple[int, str]:
    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    session.add(biz)
    session.flush()
    run = RunRow(id="run1", business_id=biz.id)
    session.add(run)
    session.flush()
    return biz.id, run.id


def _resp(query_hash: str, cost: Decimal) -> ModelResponse:
    return ModelResponse(
        model_id="claude-opus-4-7",
        provider="anthropic",
        query="best plumber",
        query_hash=query_hash,
        response_text="Acme is great",
        citations=[Citation(url="https://acme.example", title=None, snippet=None, rank=1)],
        grounded=True,
        input_tokens=100,
        output_tokens=200,
        cost_usd=cost,
        latency_ms=1000,
        raw_response_path="/tmp/x.json",  # type: ignore[arg-type]
        run_at=datetime.now(UTC),
        raw={"x": "y"},
    )


def test_persist_simulation_writes_row_with_citation_json(in_memory_db: Session) -> None:
    biz_id, run_id = _seed_run(in_memory_db)
    row = persist_simulation(
        in_memory_db,
        run_id=run_id,
        business_id=biz_id,
        query_shape="direct",
        response=_resp("h1", Decimal("0.05")),
    )
    assert row.cost_usd == Decimal("0.05")
    assert row.citations_json == [
        {"url": "https://acme.example", "title": None, "snippet": None, "rank": 1}
    ]
    assert row.query_shape == "direct"
    assert row.run_id == run_id
    assert row.business_id == biz_id
    assert row.grounded is True
    assert row.input_tokens == 100
    assert row.output_tokens == 200


def test_update_run_cost_total_sums_simulations(in_memory_db: Session) -> None:
    biz_id, run_id = _seed_run(in_memory_db)
    persist_simulation(
        in_memory_db,
        run_id=run_id,
        business_id=biz_id,
        query_shape="direct",
        response=_resp("h1", Decimal("0.05")),
    )
    persist_simulation(
        in_memory_db,
        run_id=run_id,
        business_id=biz_id,
        query_shape="direct",
        response=_resp("h2", Decimal("0.07")),
    )
    in_memory_db.flush()
    total = update_run_cost_total(in_memory_db, run_id=run_id)
    assert total == Decimal("0.12")
    run = in_memory_db.get(RunRow, run_id)
    assert run is not None
    assert run.cost_total_usd == Decimal("0.12")
