"""Cost-projection helper for the UI's simulate trigger card.

Thin wrapper over `aeo.observe.budget.estimate_simple` that takes a
`{model_id: ModelSpec}` mapping (what `load_models_config()` returns)
rather than the raw tuple form the budget module uses.
"""

from __future__ import annotations

from collections.abc import Mapping

from aeo.observe.budget import CostEstimate, estimate_simple
from aeo.simulate.models_config import ModelSpec


def estimate_simulate_cost(
    *,
    query_count: int,
    model_specs: Mapping[str, ModelSpec],
) -> CostEstimate:
    """Project the cost of `query_count` queries against the given model specs."""
    models = {
        model_id: (spec.cost_input_per_mtok, spec.cost_output_per_mtok)
        for model_id, spec in model_specs.items()
    }
    return estimate_simple(query_count=query_count, models=models)


def estimate_analyze_cost(
    *,
    simulation_count: int,
    judge_spec: ModelSpec,
    sample_rate: float = 1.0,
) -> CostEstimate:
    """Project the cost of judging `simulation_count * sample_rate` simulations.

    One judge call per sampled simulation. Sample rate truncates to int —
    matches the seeded-RNG semantics in `analyze.runner` (any rounding error
    is at most one judge call's worth of cost, ~$0.002).
    """
    effective = int(simulation_count * sample_rate)
    return estimate_simple(
        query_count=effective,
        models={"judge": (judge_spec.cost_input_per_mtok, judge_spec.cost_output_per_mtok)},
    )


__all__ = ["estimate_analyze_cost", "estimate_simulate_cost"]
