"""Cost projection for the Streamlit Analyze trigger card."""

from __future__ import annotations

from decimal import Decimal

from aeo.observe.budget import estimate_simple
from aeo.simulate.models_config import ModelSpec
from aeo.web.streamlit.cost import estimate_analyze_cost


def _spec(cost_in: str = "3.00", cost_out: str = "15.00") -> ModelSpec:
    return ModelSpec(
        provider="anthropic",
        api_model_id="x",
        cost_input_per_mtok=Decimal(cost_in),
        cost_output_per_mtok=Decimal(cost_out),
        grounding="web_search",
    )


def test_full_sample_matches_estimate_simple() -> None:
    spec = _spec()
    out = estimate_analyze_cost(simulation_count=20, judge_spec=spec, sample_rate=1.0)
    canonical = estimate_simple(
        query_count=20,
        models={"judge": (spec.cost_input_per_mtok, spec.cost_output_per_mtok)},
    )
    assert out.total_usd == canonical.total_usd


def test_half_sample_costs_half() -> None:
    spec = _spec()
    full = estimate_analyze_cost(simulation_count=20, judge_spec=spec, sample_rate=1.0)
    half = estimate_analyze_cost(simulation_count=20, judge_spec=spec, sample_rate=0.5)
    assert half.total_usd == full.total_usd / 2


def test_zero_sample_returns_zero_cost() -> None:
    spec = _spec()
    out = estimate_analyze_cost(simulation_count=20, judge_spec=spec, sample_rate=0.0)
    assert out.total_usd == Decimal("0")


def test_zero_simulations_returns_zero_cost() -> None:
    out = estimate_analyze_cost(simulation_count=0, judge_spec=_spec(), sample_rate=1.0)
    assert out.total_usd == Decimal("0")


def test_query_count_reflects_effective_sample() -> None:
    spec = _spec()
    out = estimate_analyze_cost(simulation_count=20, judge_spec=spec, sample_rate=0.5)
    assert out.query_count == 10  # 20 * 0.5
