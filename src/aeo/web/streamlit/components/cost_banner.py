"""Budget / cost banner component for cost-gated demo steps."""

from __future__ import annotations

from decimal import Decimal

import streamlit as st

from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.format import fmt_cost


def render_remaining(*, spent_today: Decimal, daily_cap: Decimal) -> None:
    """Show today's remaining budget below a paid CTA.

    Renders as a Streamlit ``caption`` so it sits visually beneath the
    primary button without competing for attention.
    """
    remaining = daily_cap - spent_today
    if remaining < Decimal("0"):
        remaining = Decimal("0")
    st.caption(
        _copy.DEMO_BUDGET_TEMPLATE.format(
            remaining=fmt_cost(remaining),
            cap=fmt_cost(daily_cap),
        )
    )


def render_cap_exceeded(*, projected: Decimal, cap: Decimal) -> None:
    """Hard-block message when projected spend exceeds the cap."""
    st.error(
        f"**{_copy.ERRORS['budget_cap_exceeded']['happened']}**  \n"
        f"Projected: {fmt_cost(projected)} · Cap: {fmt_cost(cap)}.  \n"
        f"{_copy.ERRORS['budget_cap_exceeded']['to_do']}"
    )


__all__ = ["render_cap_exceeded", "render_remaining"]
