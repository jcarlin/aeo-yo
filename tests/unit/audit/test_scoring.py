"""Composite scoring (PRD §8.2).

Bands (`AuditResult.band`):
    81-100 -> Strong
    61-80  -> Adequate
    31-60  -> Poor
    0-30   -> Critical
"""

from __future__ import annotations

import math

import pytest

from aeo.audit import scoring


@pytest.mark.parametrize(
    ("score", "expected_band"),
    [
        (0.0, "Critical"),
        (15.0, "Critical"),
        (30.0, "Critical"),
        (30.5, "Poor"),
        (50.0, "Poor"),
        (60.0, "Poor"),
        (60.5, "Adequate"),
        (75.0, "Adequate"),
        (80.0, "Adequate"),
        (80.5, "Strong"),
        (95.0, "Strong"),
        (100.0, "Strong"),
    ],
)
def test_band_for_score(score: float, expected_band: str) -> None:
    assert scoring.band_for(score) == expected_band


def test_score_sum_full_marks() -> None:
    # Per-checker points_possible sum must equal 100 (PRD §8.2).
    assert math.isclose(scoring.MAX_SCORE, 100.0)


def test_score_total_sums_check_results() -> None:
    """Given a list of CheckResults, the composite total is the sum."""
    from aeo.types.audit import CheckResult

    results = [
        CheckResult(
            checker_id="x", points_earned=7.0, points_possible=10.0, status="warn"
        ),
        CheckResult(
            checker_id="y", points_earned=3.0, points_possible=5.0, status="warn"
        ),
    ]
    assert math.isclose(scoring.total_points(results), 10.0)
