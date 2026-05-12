"""Models & Pricing page: read-only models.yaml viewer + cost calculator."""

from __future__ import annotations

import streamlit as st

from aeo.simulate.models_config import load_models_config
from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.cost import estimate_simulate_cost
from aeo.web.streamlit.format import fmt_cost, fmt_cost_tiny


def render() -> None:
    st.header(_copy.MODELS_TITLE)
    st.caption(_copy.MODELS_INTRO)
    try:
        specs = load_models_config()
    except FileNotFoundError:
        st.error(_copy.render_error("models_config_missing"))
        return
    except Exception as exc:  # noqa: BLE001 — surface to the UI
        st.error(
            f"**{_copy.ERRORS['models_config_invalid']['happened']}**  \n"
            f"{exc}.  \n{_copy.ERRORS['models_config_invalid']['to_do']}"
        )
        return

    st.subheader(_copy.MODELS_CONFIGURED_SUBHEADER)
    table = [
        {
            _copy.MODELS_COLUMN_HEADERS[0]: mid,
            _copy.MODELS_COLUMN_HEADERS[1]: s.provider,
            _copy.MODELS_COLUMN_HEADERS[2]: s.api_model_id,
            _copy.MODELS_COLUMN_HEADERS[3]: float(s.cost_input_per_mtok),
            _copy.MODELS_COLUMN_HEADERS[4]: float(s.cost_output_per_mtok),
            _copy.MODELS_COLUMN_HEADERS[5]: s.grounding,
        }
        for mid, s in specs.items()
    ]
    st.dataframe(table, width="stretch", hide_index=True)

    st.subheader(_copy.MODELS_CALCULATOR_SUBHEADER)
    st.caption(_copy.MODELS_CALCULATOR_INTRO)
    with st.expander(_copy.MODELS_COST_MATH_LABEL):
        st.markdown(_copy.MODELS_COST_MATH)

    col_q, col_m = st.columns([1, 3])
    query_count = col_q.number_input(
        "Queries", min_value=1, max_value=2000, value=20, step=5
    )
    chosen = col_m.multiselect(
        "Models",
        options=list(specs.keys()),
        default=list(specs.keys())[: min(2, len(specs))],
    )
    if not chosen:
        st.info(_copy.render_error("no_models_selected"))
        return
    estimate = estimate_simulate_cost(
        query_count=int(query_count),
        model_specs={mid: specs[mid] for mid in chosen},
    )
    col_a, col_b = st.columns(2)
    col_a.metric("Total projected", fmt_cost(estimate.total_usd))
    col_b.metric(
        "Per-query average",
        fmt_cost_tiny(estimate.total_usd / int(query_count)),
    )
    st.dataframe(
        [
            {"Model": mid, "Projected cost": fmt_cost_tiny(cost)}
            for mid, cost in estimate.per_model.items()
        ],
        width="stretch",
        hide_index=True,
    )


__all__ = ["render"]
