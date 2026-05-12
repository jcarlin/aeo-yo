"""Per-call cost tracking and monthly aggregation.

LLM clients (Phase 3+) write `cost_usd` directly into `simulations` and
`analyses` ORM rows. This module provides aggregation and the daily
spend log used by `aeo costs`.

PRD §8.10: every call logs cost; aggregate per run; daily and monthly
summaries via CLI.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aeo.paths import spend_log

CostKind = Literal["simulation", "judge", "bank_suggest", "other"]


def log_spend(
    *,
    run_id: str,
    kind: CostKind,
    model_id: str,
    provider: str,
    cost_usd: Decimal,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> None:
    """Append a spend entry to `data/logs/spend.jsonl`.

    Authoritative cost data lives in DB rows; this log is for cheap
    cross-cutting queries and human inspection.
    """
    record = {
        "ts": datetime.now(UTC).isoformat(),
        "run_id": run_id,
        "kind": kind,
        "model_id": model_id,
        "provider": provider,
        "cost_usd": str(cost_usd),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }
    path = spend_log()
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def aggregate_run_cost(session: Session, run_id: str) -> Decimal:
    """Sum all simulation + judge costs for a run."""
    from aeo.persist.models import AnalysisRow, SimulationRow

    sim_total = session.execute(
        select(func.coalesce(func.sum(SimulationRow.cost_usd), 0)).where(
            SimulationRow.run_id == run_id
        )
    ).scalar_one()
    judge_total = session.execute(
        select(func.coalesce(func.sum(AnalysisRow.judge_cost_usd), 0))
        .join(SimulationRow, AnalysisRow.simulation_id == SimulationRow.id)
        .where(SimulationRow.run_id == run_id)
    ).scalar_one()
    return Decimal(str(sim_total)) + Decimal(str(judge_total))


def aggregate_daily_cost(session: Session, date_iso: str) -> Decimal:
    """Sum all simulation + judge costs incurred on a given UTC date (YYYY-MM-DD)."""
    from aeo.persist.models import AnalysisRow, SimulationRow

    start = datetime.fromisoformat(f"{date_iso}T00:00:00+00:00")
    end = datetime.fromisoformat(f"{date_iso}T23:59:59.999999+00:00")

    sim_total = session.execute(
        select(func.coalesce(func.sum(SimulationRow.cost_usd), 0)).where(
            SimulationRow.run_at >= start, SimulationRow.run_at <= end
        )
    ).scalar_one()
    judge_total = session.execute(
        select(func.coalesce(func.sum(AnalysisRow.judge_cost_usd), 0)).where(
            AnalysisRow.created_at >= start, AnalysisRow.created_at <= end
        )
    ).scalar_one()
    return Decimal(str(sim_total)) + Decimal(str(judge_total))


def aggregate_monthly_by_model(session: Session, year_month: str) -> dict[str, Decimal]:
    """Return per-model cost breakdown for a YYYY-MM month (UTC)."""
    from aeo.persist.models import SimulationRow

    start = datetime.fromisoformat(f"{year_month}-01T00:00:00+00:00")
    end_year = start.year + (1 if start.month == 12 else 0)
    end_month = 1 if start.month == 12 else start.month + 1
    end = datetime(end_year, end_month, 1, tzinfo=UTC)

    rows = session.execute(
        select(SimulationRow.model_id, func.sum(SimulationRow.cost_usd))
        .where(SimulationRow.run_at >= start, SimulationRow.run_at < end)
        .group_by(SimulationRow.model_id)
    ).all()
    return {model_id: Decimal(str(total)) for model_id, total in rows}


def aggregate_monthly_by_vertical(session: Session, year_month: str) -> dict[str, Decimal]:
    """Return per-vertical cost breakdown for a YYYY-MM month (UTC)."""
    from aeo.persist.models import BusinessRow, RunRow, SimulationRow

    start = datetime.fromisoformat(f"{year_month}-01T00:00:00+00:00")
    end_year = start.year + (1 if start.month == 12 else 0)
    end_month = 1 if start.month == 12 else start.month + 1
    end = datetime(end_year, end_month, 1, tzinfo=UTC)

    rows = session.execute(
        select(BusinessRow.vertical, func.sum(SimulationRow.cost_usd))
        .join(RunRow, SimulationRow.run_id == RunRow.id)
        .join(BusinessRow, RunRow.business_id == BusinessRow.id)
        .where(SimulationRow.run_at >= start, SimulationRow.run_at < end)
        .group_by(BusinessRow.vertical)
    ).all()
    return {vertical: Decimal(str(total)) for vertical, total in rows}
