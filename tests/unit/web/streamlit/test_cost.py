"""Tests for the cost-projection helper exposed to the UI."""

from __future__ import annotations

from decimal import Decimal

from aeo.observe.budget import estimate_simple
from aeo.simulate.models_config import ModelSpec
from aeo.web.streamlit.cost import estimate_simulate_cost


def _spec(cost_in: str, cost_out: str) -> ModelSpec:
    return ModelSpec(
        provider="anthropic",
        api_model_id="x",
        cost_input_per_mtok=Decimal(cost_in),
        cost_output_per_mtok=Decimal(cost_out),
        grounding="web_search",
    )


def test_returns_zero_when_no_models() -> None:
    out = estimate_simulate_cost(query_count=10, model_specs={})
    assert out.total_usd == Decimal("0")
    assert out.per_model == {}


def test_returns_zero_when_no_queries() -> None:
    out = estimate_simulate_cost(query_count=0, model_specs={"a": _spec("3.00", "15.00")})
    assert out.total_usd == Decimal("0")


def test_matches_estimate_simple_for_same_inputs() -> None:
    """The UI helper must defer to aeo.observe.budget.estimate_simple."""
    specs = {
        "claude-x": _spec("15.00", "75.00"),
        "gpt-y": _spec("5.00", "25.00"),
    }
    ours = estimate_simulate_cost(query_count=20, model_specs=specs)
    canonical = estimate_simple(
        query_count=20,
        models={mid: (s.cost_input_per_mtok, s.cost_output_per_mtok) for mid, s in specs.items()},
    )
    assert ours.total_usd == canonical.total_usd
    assert ours.per_model == canonical.per_model
    assert ours.query_count == canonical.query_count
    assert ours.model_count == canonical.model_count


def test_scales_linearly_in_query_count() -> None:
    specs = {"m": _spec("3.00", "15.00")}
    a = estimate_simulate_cost(query_count=10, model_specs=specs)
    b = estimate_simulate_cost(query_count=20, model_specs=specs)
    assert b.total_usd == a.total_usd * 2
