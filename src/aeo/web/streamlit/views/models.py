"""Models & Costs page: read-only models.yaml viewer + cost calculator."""

from __future__ import annotations

import streamlit as st

from aeo.simulate.models_config import load_models_config
from aeo.web.streamlit.cost import estimate_simulate_cost


def render() -> None:
    st.header("Models & Costs")
    try:
        specs = load_models_config()
    except Exception as exc:  # noqa: BLE001 — surface to the UI
        st.error(f"Failed to load `config/models.yaml`: {exc}")
        return

    st.subheader("Configured models")
    table = [
        {
            "model_id": mid,
            "provider": s.provider,
            "api_model_id": s.api_model_id,
            "input $/Mtok": float(s.cost_input_per_mtok),
            "output $/Mtok": float(s.cost_output_per_mtok),
            "grounding": s.grounding,
        }
        for mid, s in specs.items()
    ]
    st.dataframe(table, width="stretch", hide_index=True)

    st.subheader("Cost calculator")
    st.caption(
        "Projects total spend for a single simulate run. Token defaults match "
        "`aeo.observe.budget.estimate_simple` (800 in / 600 out per query)."
    )
    col_q, col_m = st.columns([1, 3])
    query_count = col_q.number_input("Queries", min_value=1, max_value=2000, value=20, step=5)
    chosen = col_m.multiselect(
        "Models",
        options=list(specs.keys()),
        default=list(specs.keys())[: min(2, len(specs))],
    )
    if not chosen:
        st.info("Pick at least one model.")
        return
    estimate = estimate_simulate_cost(
        query_count=int(query_count),
        model_specs={mid: specs[mid] for mid in chosen},
    )
    col_a, col_b = st.columns(2)
    col_a.metric("Total projected", f"${estimate.total_usd:.4f}")
    col_b.metric("Per-query average", f"${(estimate.total_usd / int(query_count)):.4f}")
    st.dataframe(
        [{"model": mid, "projected_usd": float(cost)} for mid, cost in estimate.per_model.items()],
        width="stretch",
        hide_index=True,
    )


__all__ = ["render"]
