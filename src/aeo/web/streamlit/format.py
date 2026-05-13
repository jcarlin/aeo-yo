"""Number, time, and cost formatters for the Streamlit dev UI.

All user-facing values in the Streamlit app should go through one of
these helpers — they produce consistent, human-readable strings and
keep call sites free of formatting noise.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from aeo.audit.scoring import Band, band_for

_BAND_COLORS: dict[Band, str] = {
    "Critical": "red",
    "Poor": "orange",
    "Adequate": "yellow",
    "Strong": "green",
}


def fmt_duration(seconds: float) -> str:
    """Human-readable duration string.

    Examples: ``"5.4s"``, ``"1m 23s"``, ``"2h 13m"``.
    """
    if seconds < 0:
        raise ValueError(f"duration cannot be negative: {seconds}")
    if seconds < 60:
        if seconds < 10 and seconds != int(seconds):
            return f"{seconds:.1f}s"
        return f"{int(seconds)}s"
    if seconds < 3600:
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes}m {secs}s"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    return f"{hours}h {minutes}m"


def fmt_cost(value: Decimal) -> str:
    """USD amount with two-decimal precision and thousands separator.

    Examples: ``"$3.20"``, ``"$1,234.50"``.
    """
    quantized = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${quantized:,.2f}"


def fmt_cost_tiny(value: Decimal) -> str:
    """USD amount with four-decimal precision — for per-call LLM costs.

    Example: ``"$0.0034"``.
    """
    quantized = Decimal(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return f"${quantized:,.4f}"


def fmt_count(n: int) -> str:
    """Integer count with thousands separator."""
    return f"{n:,}"


def fmt_run_id(uuid_hex: str | None) -> str:
    """Truncate a UUID hex for display: first 8 chars + ellipsis.

    The full ID stays available in tooltips and URL params.
    """
    if not uuid_hex:
        return "—"
    if len(uuid_hex) <= 8:
        return uuid_hex
    return f"{uuid_hex[:8]}…"


def fmt_band(score: float, max_score: float = 100.0) -> tuple[Band, str]:
    """Return the audit band and a color hint for the score.

    Delegates band assignment to :func:`aeo.audit.scoring.band_for` so UI
    labels never drift from the canonical scoring rules. `max_score` defaults
    to 100 for back-compat with older Streamlit call sites; new callers should
    pass `audit.score_max` so the bands rescale with the registry.
    """
    band = band_for(score, max_score=max_score)
    return band, _BAND_COLORS[band]


__all__ = [
    "fmt_band",
    "fmt_cost",
    "fmt_cost_tiny",
    "fmt_count",
    "fmt_duration",
    "fmt_run_id",
]
