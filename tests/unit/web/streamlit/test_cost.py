"""Tests for the cost-projection helper exposed to the UI."""

from __future__ import annotations

from decimal import Decimal

from aeo.observe.budget import estimate_simple
from aeo.simulate.models_config import ModelSpec
from aeo.web.streamlit.cost import estimate_analyze_cost, estimate_simulate_cost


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


# ---------- estimate_analyze_cost ----------


def test_analyze_returns_zero_when_no_simulations() -> None:
    out = estimate_analyze_cost(simulation_count=0, judge_spec=_spec("3.00", "15.00"))
    assert out.total_usd == Decimal("0")


def test_analyze_returns_zero_when_sample_rate_zero() -> None:
    out = estimate_analyze_cost(
        simulation_count=100, judge_spec=_spec("3.00", "15.00"), sample_rate=0.0
    )
    assert out.total_usd == Decimal("0")
    assert out.query_count == 0


def test_analyze_scales_linearly_in_simulation_count() -> None:
    judge = _spec("3.00", "15.00")
    a = estimate_analyze_cost(simulation_count=10, judge_spec=judge)
    b = estimate_analyze_cost(simulation_count=20, judge_spec=judge)
    assert b.total_usd == a.total_usd * 2


def test_analyze_sample_rate_truncates_to_int() -> None:
    """1.5 effective calls becomes 1 — matches the seeded-RNG comment in cost.py."""
    judge = _spec("3.00", "15.00")
    out = estimate_analyze_cost(simulation_count=3, judge_spec=judge, sample_rate=0.5)
    one_call = estimate_analyze_cost(simulation_count=1, judge_spec=judge)
    # 3 * 0.5 = 1.5, truncated to 1 effective judge call.
    assert out.query_count == 1
    assert out.total_usd == one_call.total_usd


def test_analyze_matches_estimate_simple_for_same_inputs() -> None:
    """The analyze helper must defer to estimate_simple with judge as the sole model."""
    judge = _spec("4.00", "20.00")
    ours = estimate_analyze_cost(simulation_count=50, judge_spec=judge, sample_rate=0.4)
    canonical = estimate_simple(
        query_count=int(50 * 0.4),
        models={"judge": (judge.cost_input_per_mtok, judge.cost_output_per_mtok)},
    )
    assert ours.total_usd == canonical.total_usd
    assert ours.query_count == canonical.query_count
    assert ours.model_count == canonical.model_count
