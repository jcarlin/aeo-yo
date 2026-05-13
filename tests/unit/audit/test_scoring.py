"""Composite scoring (PRD §8.2).

Bands are now percentage-aware so the iAR-parity checkers can grow the scale
without breaking the rubric:

    >80% -> Strong
    >60% -> Adequate
    >30% -> Poor
    else -> Critical

`scoring.max_score(checkers)` sums each checker's POINTS_POSSIBLE — replaces
the old `MAX_SCORE = 100.0` constant.
"""

from __future__ import annotations

import math

import pytest

from aeo.audit import runner, scoring


@pytest.mark.parametrize(
    ("score", "max_score", "expected_band"),
    [
        # Old 100-pt scale — semantics must hold exactly.
        (0.0, 100.0, "Critical"),
        (15.0, 100.0, "Critical"),
        (30.0, 100.0, "Critical"),
        (30.5, 100.0, "Poor"),
        (50.0, 100.0, "Poor"),
        (60.0, 100.0, "Poor"),
        (60.5, 100.0, "Adequate"),
        (75.0, 100.0, "Adequate"),
        (80.0, 100.0, "Adequate"),
        (80.5, 100.0, "Strong"),
        (95.0, 100.0, "Strong"),
        (100.0, 100.0, "Strong"),
        # New 119-pt scale (Part A adds 5 checkers worth 19 points).
        (0.0, 119.0, "Critical"),
        (35.0, 119.0, "Critical"),       # 29.4%
        (36.0, 119.0, "Poor"),           # 30.25%
        (71.5, 119.0, "Adequate"),       # 60.08%
        (95.2, 119.0, "Adequate"),       # 80.0% — boundary
        (95.3, 119.0, "Strong"),         # 80.08%
        (112.0, 119.0, "Strong"),
    ],
)
def test_band_for_score_percentage_aware(
    score: float, max_score: float, expected_band: str
) -> None:
    assert scoring.band_for(score, max_score=max_score) == expected_band


def test_max_score_sums_checker_points_possible() -> None:
    """`scoring.max_score(CHECKERS)` replaces the old constant `MAX_SCORE`.

    The 10 original PRD §8.2 checkers sum to 100; the 5 iAR-parity additions
    contribute 19 (4+4+3+4+4) for a total of 119.
    """
    assert math.isclose(scoring.max_score(runner.CHECKERS), 119.0)


def test_score_total_sums_check_results() -> None:
    """Given a list of CheckResults, the composite total is the sum."""
    from aeo.types.audit import CheckResult

    results = [
        CheckResult(checker_id="x", points_earned=7.0, points_possible=10.0, status="warn"),
        CheckResult(checker_id="y", points_earned=3.0, points_possible=5.0, status="warn"),
    ]
    assert math.isclose(scoring.total_points(results), 10.0)


def test_band_for_zero_max_score_is_critical() -> None:
    """Defensive: max_score=0 shouldn't ZeroDivisionError; treat as Critical."""
    assert scoring.band_for(0.0, max_score=0.0) == "Critical"
