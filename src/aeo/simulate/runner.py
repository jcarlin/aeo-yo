"""Concurrent multi-model query runner.

For each (query, client) pair, runs `client.query()` under an
`asyncio.Semaphore` bounded by `settings.simulate.concurrency`, then
persists the response. Snapshot blobs are written inside the client
before `persist_simulation` runs, so a DB crash leaves an orphan blob
on disk (acceptable) but never an orphan SimulationRow.

Pre-flight cost estimation runs before any HTTP traffic; budget caps
abort the whole run unless `--force` is set.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from aeo.config import settings
from aeo.observe.budget import (
    BudgetCap,
    CostEstimate,
    check_daily_cap,
    check_run_cap,
    estimate_simple,
)
from aeo.observe.costs import log_spend
from aeo.observe.logging import bind_run_id, get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.persist import persist_simulation, update_run_cost_total
from aeo.simulate.query_bank import build_query_bank
from aeo.types.business import BusinessProfile
from aeo.types.simulate import ModelResponse, Query

log = get_logger(__name__)


class RunSimulateResult(BaseModel):
    """Outcome of one simulate run.

    `arbitrary_types_allowed` because `CostEstimate` is a sibling Pydantic
    model and the embedded `simulations` list contains `ModelResponse`
    (which itself holds `dict[str, Any]` for the raw response).
    """

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    run_id: str
    queries_planned: int
    simulations: list[ModelResponse]
    cost_total_usd: Decimal
    projected_cost_usd: Decimal
    estimate: CostEstimate
    errors: list[dict[str, str]]
    dry_run: bool = False


async def run_simulate(
    *,
    run_id: str,
    business_id: int,
    business: BusinessProfile,
    vertical_path: Path,
    clients: list[ModelClient],
    session: Session,
    queries: list[Query] | None = None,
    dry_run: bool = False,
    yes: bool = False,
    force: bool = False,
) -> RunSimulateResult:
    """Run the query bank across `clients` and persist responses."""
    with bind_run_id(run_id, module="simulate.runner"):
        if queries is None:
            queries = build_query_bank(business=business, vertical_path=vertical_path)
        log.info(
            "simulate_queries_planned",
            count=len(queries),
            models=[c.model_id for c in clients],
        )

        # Pre-flight estimate over (query x client) fan-out.
        models_for_estimate = {
            c.model_id: (c.spec.cost_input_per_mtok, c.spec.cost_output_per_mtok) for c in clients
        }
        estimate = estimate_simple(query_count=len(queries), models=models_for_estimate)
        log.info("simulate_preflight_estimate", total_usd=str(estimate.total_usd))

        cap = BudgetCap.from_settings()
        if not force:
            check_run_cap(
                session, run_id=run_id, projected_additional_usd=estimate.total_usd, cap=cap
            )
            check_daily_cap(session, projected_additional_usd=estimate.total_usd, cap=cap)

        if dry_run:
            return RunSimulateResult(
                run_id=run_id,
                queries_planned=len(queries),
                simulations=[],
                cost_total_usd=Decimal("0"),
                projected_cost_usd=estimate.total_usd,
                estimate=estimate,
                errors=[],
                dry_run=True,
            )

        sem = asyncio.Semaphore(settings.simulate.concurrency)
        errors: list[dict[str, str]] = []

        async def _one(query: Query, client: ModelClient) -> ModelResponse | None:
            async with sem:
                try:
                    resp = await client.query(query, run_id=run_id)
                except ProviderAuthError:
                    raise  # fail-fast: bad env
                except Exception as e:  # noqa: BLE001 — collected, not silenced
                    log.warning(
                        "simulate_call_failed",
                        model_id=client.model_id,
                        query_hash=query.hash,
                        error=str(e),
                    )
                    errors.append(
                        {
                            "model_id": client.model_id,
                            "query_hash": query.hash,
                            "error": str(e),
                        }
                    )
                    return None
                # Snapshot was already written inside client.query before this returned.
                row = persist_simulation(
                    session,
                    run_id=run_id,
                    business_id=business_id,
                    query_shape=query.shape,
                    response=resp,
                )
                log_spend(
                    run_id=run_id,
                    kind="simulation",
                    model_id=client.model_id,
                    provider=client.provider,
                    cost_usd=resp.cost_usd,
                    input_tokens=resp.input_tokens,
                    output_tokens=resp.output_tokens,
                )
                log.info(
                    "simulate_call_persisted",
                    model_id=client.model_id,
                    query_hash=query.hash,
                    cost_usd=str(resp.cost_usd),
                    row_id=row.id,
                )
                return resp

        tasks = [_one(q, c) for q in queries for c in clients]
        results = await asyncio.gather(*tasks, return_exceptions=False)
        sims = [r for r in results if r is not None]

        total = update_run_cost_total(session, run_id=run_id)
        log.info(
            "simulate_complete",
            sim_count=len(sims),
            errors=len(errors),
            cost_total_usd=str(total),
        )

        return RunSimulateResult(
            run_id=run_id,
            queries_planned=len(queries),
            simulations=sims,
            cost_total_usd=total,
            projected_cost_usd=estimate.total_usd,
            estimate=estimate,
            errors=errors,
            dry_run=False,
        )
