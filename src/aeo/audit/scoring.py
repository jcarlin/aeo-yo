"""Composite AEO score and band classification (PRD §8.2).

Bands:
    81-100 -> Strong
    61-80  -> Adequate
    31-60  -> Poor
    0-30   -> Critical
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from aeo.types.audit import CheckResult

MAX_SCORE: float = 100.0

Band = Literal["Critical", "Poor", "Adequate", "Strong"]


def band_for(score: float) -> Band:
    if score > 80.0:
        return "Strong"
    if score > 60.0:
        return "Adequate"
    if score > 30.0:
        return "Poor"
    return "Critical"


def total_points(results: Iterable[CheckResult]) -> float:
    return sum(r.points_earned for r in results)
