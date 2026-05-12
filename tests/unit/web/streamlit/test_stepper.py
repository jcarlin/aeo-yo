"""Tests for the stepper component's pure logic (glyph / color mappings)."""

from __future__ import annotations

import pytest

from aeo.web.streamlit.components.stepper import (
    StepState,
    color_for,
    glyph_for,
)


class TestGlyph:
    @pytest.mark.parametrize(
        ("state", "glyph"),
        [
            ("pending", "○"),
            ("running", "◐"),
            ("done", "●"),
            ("failed", "✗"),
        ],
    )
    def test_known_states(self, state: StepState, glyph: str) -> None:
        assert glyph_for(state) == glyph


class TestColor:
    @pytest.mark.parametrize(
        "state",
        ["pending", "running", "done", "failed"],
    )
    def test_returns_non_empty(self, state: StepState) -> None:
        out = color_for(state)
        assert isinstance(out, str)
        assert out.strip()

    def test_pending_is_gray(self) -> None:
        assert color_for("pending") == "gray"
