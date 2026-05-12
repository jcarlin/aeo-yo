"""Horizontal stepper component for the demo page.

State-to-glyph and state-to-color mappings are pure functions, fully
unit-testable in isolation. The Streamlit rendering is a thin wrapper
that lays out four columns above the active step's body.
"""

from __future__ import annotations

from typing import Literal

import streamlit as st

StepState = Literal["pending", "running", "done", "failed"]


_GLYPHS: dict[StepState, str] = {
    "pending": "○",
    "running": "◐",
    "done": "●",
    "failed": "✗",
}

_COLORS: dict[StepState, str] = {
    "pending": "gray",
    "running": "#1f77b4",  # blue
    "done": "#2ca02c",     # green
    "failed": "#d62728",   # red
}


def glyph_for(state: StepState) -> str:
    """Unicode glyph for a stepper state."""
    return _GLYPHS[state]


def color_for(state: StepState) -> str:
    """Color (named or hex) for a stepper state."""
    return _COLORS[state]


def render(
    *,
    labels: list[str],
    states: list[StepState],
    current_index: int,
) -> None:
    """Render the stepper as a row of columns.

    ``labels`` and ``states`` must be the same length. ``current_index``
    is the zero-based index of the active phase; that label gets a bold
    treatment. Pure rendering — caller drives state from the page logic.
    """
    if len(labels) != len(states):
        raise ValueError(
            f"labels ({len(labels)}) and states ({len(states)}) must match"
        )
    if not 0 <= current_index < len(labels):
        raise ValueError(
            f"current_index {current_index} out of range [0, {len(labels)})"
        )

    cols = st.columns(len(labels))
    for i, (col, label, state) in enumerate(zip(cols, labels, states, strict=True)):
        glyph = glyph_for(state)
        color = color_for(state)
        is_current = i == current_index
        weight = "bold" if is_current else "normal"
        with col:
            st.markdown(
                "<div style='text-align:center; font-size:32px; line-height:1.1;"
                f" color:{color};'>{glyph}</div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                "<div style='text-align:center; font-size:13px;"
                f" font-weight:{weight};'>{label}</div>",
                unsafe_allow_html=True,
            )


__all__ = ["StepState", "color_for", "glyph_for", "render"]
