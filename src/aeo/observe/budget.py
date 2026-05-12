"""Budget caps and pre-flight estimation.

PRD §8.10: hard caps on per-run, per-batch, and daily spend. Pre-flight
estimates projected spend before any LLM call; aborts if cap exceeded.
`--force` overrides with explicit confirmation.

Estimation accuracy target: ≤20% deviation from actual on cassette runs
(Phase 3 gate).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from aeo.config import settings
from aeo.observe.costs import aggregate_daily_cost, aggregate_run_cost

CapKind = Literal["run", "batch", "daily"]


class BudgetExceeded(Exception):
    """Raised when a budget cap is breached."""

    def __init__(self, kind: CapKind, projected: Decimal, cap: Decimal):
        self.kind = kind
        self.projected = projected
        self.cap = cap
        super().__init__(
            f"Budget cap exceeded ({kind}): projected ${projected:.2f} > cap ${cap:.2f}"
        )


class BudgetCap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    per_run_usd: Decimal
    per_batch_usd: Decimal
    daily_usd: Decimal

    @classmethod
    def from_settings(cls) -> BudgetCap:
        return cls(
            per_run_usd=Decimal(str(settings.budgets.per_run_hard_cap_usd)),
            per_batch_usd=Decimal(str(settings.budgets.per_batch_hard_cap_usd)),
            daily_usd=Decimal(str(settings.budgets.daily_hard_cap_usd)),
        )


class CostEstimate(BaseModel):
    """Output of a pre-flight estimator. Used by simulate/runner before any HTTP call."""

    model_config = ConfigDict(extra="forbid")

    total_usd: Decimal
    per_model: dict[str, Decimal]  # model_id -> projected $
    query_count: int
    model_count: int


def estimate_simple(
    *,
    query_count: int,
    models: dict[str, tuple[Decimal, Decimal]],
    avg_input_tokens: int = 800,
    avg_output_tokens: int = 600,
) -> CostEstimate:
    """Simple per-query x per-model cost estimate.

    `models` maps model_id -> (cost_input_per_mtok, cost_output_per_mtok).
    Token defaults are typical for AEO queries with web grounding.
    """
    per_model: dict[str, Decimal] = {}
    total = Decimal("0")
    for model_id, (cost_in, cost_out) in models.items():
        per_query_cost = (Decimal(avg_input_tokens) / Decimal(1_000_000)) * cost_in + (
            Decimal(avg_output_tokens) / Decimal(1_000_000)
        ) * cost_out
        model_total = per_query_cost * Decimal(query_count)
        per_model[model_id] = model_total
        total += model_total
    return CostEstimate(
        total_usd=total,
        per_model=per_model,
        query_count=query_count,
        model_count=len(models),
    )


def check_run_cap(
    session: Session,
    *,
    run_id: str,
    projected_additional_usd: Decimal,
    cap: BudgetCap | None = None,
) -> None:
    """Raise BudgetExceeded if (already-spent + projected) > per-run cap."""
    cap = cap or BudgetCap.from_settings()
    already = aggregate_run_cost(session, run_id)
    if already + projected_additional_usd > cap.per_run_usd:
        raise BudgetExceeded("run", already + projected_additional_usd, cap.per_run_usd)


def check_daily_cap(
    session: Session,
    *,
    projected_additional_usd: Decimal,
    cap: BudgetCap | None = None,
) -> None:
    """Raise BudgetExceeded if today's spend + projected > daily cap."""
    cap = cap or BudgetCap.from_settings()
    today = datetime.now(UTC).date().isoformat()
    already = aggregate_daily_cost(session, today)
    if already + projected_additional_usd > cap.daily_usd:
        raise BudgetExceeded("daily", already + projected_additional_usd, cap.daily_usd)


def check_batch_cap(
    *,
    batch_total_so_far_usd: Decimal,
    projected_additional_usd: Decimal,
    cap: BudgetCap | None = None,
) -> None:
    """Raise BudgetExceeded if (batch-so-far + projected) > per-batch cap."""
    cap = cap or BudgetCap.from_settings()
    if batch_total_so_far_usd + projected_additional_usd > cap.per_batch_usd:
        raise BudgetExceeded(
            "batch",
            batch_total_so_far_usd + projected_additional_usd,
            cap.per_batch_usd,
        )
