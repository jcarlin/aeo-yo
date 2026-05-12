"""Persistence helpers for simulation results.

`persist_simulation` is called by the runner after the snapshot blob has
already been written by the provider client; failure here leaves an
orphan blob (acceptable) but never an orphan SimulationRow.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aeo.persist.models import RunRow, SimulationRow
from aeo.types.simulate import ModelResponse


def persist_simulation(
    session: Session,
    *,
    run_id: str,
    business_id: int,
    query_shape: str,
    response: ModelResponse,
) -> SimulationRow:
    """Insert a SimulationRow for one (query, model) response."""
    row = SimulationRow(
        run_id=run_id,
        business_id=business_id,
        query=response.query,
        query_hash=response.query_hash,
        query_shape=query_shape,
        model_id=response.model_id,
        provider=response.provider,
        response_text=response.response_text,
        citations_json=[c.model_dump() for c in response.citations],
        grounded=response.grounded,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
        latency_ms=response.latency_ms,
        raw_response_path=str(response.raw_response_path),
        run_at=response.run_at,
    )
    session.add(row)
    session.flush()
    return row


def update_run_cost_total(session: Session, *, run_id: str) -> Decimal:
    """Sum SimulationRow.cost_usd for a run and write back to RunRow.cost_total_usd."""
    total = session.execute(
        select(func.coalesce(func.sum(SimulationRow.cost_usd), 0)).where(
            SimulationRow.run_id == run_id
        )
    ).scalar_one()
    total_d = Decimal(str(total))
    run = session.get(RunRow, run_id)
    if run is not None:
        run.cost_total_usd = total_d
        session.flush()
    return total_d
