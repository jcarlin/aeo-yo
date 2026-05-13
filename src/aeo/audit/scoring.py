"""Composite AEO score and band classification (PRD §8.2).

Bands are percentage-aware so the iAR-parity expansion (10 → 15 checkers,
100 → 119 max) can land without breaking the rubric:

    >80% -> Strong
    >60% -> Adequate
    >30% -> Poor
    else -> Critical

`max_score(checkers)` replaces the old `MAX_SCORE` constant — it sums each
registered checker's `POINTS_POSSIBLE` so future churn doesn't require touching
every caller.
"""

from __future__ import annotations

from collections.abc import Iterable
from types import ModuleType
from typing import Literal

from aeo.types.audit import CheckResult

Band = Literal["Critical", "Poor", "Adequate", "Strong"]


def max_score(checkers: Iterable[ModuleType]) -> float:
    """Sum `POINTS_POSSIBLE` across every registered checker."""
    return sum(float(c.POINTS_POSSIBLE) for c in checkers)


def band_for(score: float, *, max_score: float) -> Band:
    pct = (score / max_score) if max_score > 0 else 0.0
    if pct > 0.80:
        return "Strong"
    if pct > 0.60:
        return "Adequate"
    if pct > 0.30:
        return "Poor"
    return "Critical"


def total_points(results: Iterable[CheckResult]) -> float:
    return sum(r.points_earned for r in results)
