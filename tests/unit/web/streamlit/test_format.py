"""Tests for the Streamlit number/time/cost formatters."""

from __future__ import annotations

from decimal import Decimal

import pytest

from aeo.web.streamlit.format import (
    fmt_band,
    fmt_cost,
    fmt_cost_tiny,
    fmt_count,
    fmt_duration,
    fmt_run_id,
)


class TestFmtDuration:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (0, "0s"),
            (0.5, "0.5s"),
            (5.4, "5.4s"),
            (10, "10s"),
            (30, "30s"),
            (59.9, "59s"),
            (60, "1m 0s"),
            (83, "1m 23s"),
            (119.7, "1m 59s"),
            (3599, "59m 59s"),
            (3600, "1h 0m"),
            (3660, "1h 1m"),
            (8000, "2h 13m"),
            (86400, "24h 0m"),
        ],
    )
    def test_format(self, seconds: float, expected: str) -> None:
        assert fmt_duration(seconds) == expected

    def test_negative_raises(self) -> None:
        with pytest.raises(ValueError):
            fmt_duration(-1)


class TestFmtCost:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (Decimal("0"), "$0.00"),
            (Decimal("0.00"), "$0.00"),
            (Decimal("0.005"), "$0.01"),
            (Decimal("3.20"), "$3.20"),
            (Decimal("3.198"), "$3.20"),
            (Decimal("3.194"), "$3.19"),
            (Decimal("123.456"), "$123.46"),
            (Decimal("1234.5"), "$1,234.50"),
        ],
    )
    def test_format(self, value: Decimal, expected: str) -> None:
        assert fmt_cost(value) == expected


class TestFmtCostTiny:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (Decimal("0"), "$0.0000"),
            (Decimal("0.0034"), "$0.0034"),
            (Decimal("0.00001"), "$0.0000"),
            (Decimal("0.0001"), "$0.0001"),
            (Decimal("0.1234"), "$0.1234"),
            (Decimal("1.2345"), "$1.2345"),
        ],
    )
    def test_format(self, value: Decimal, expected: str) -> None:
        assert fmt_cost_tiny(value) == expected


class TestFmtCount:
    @pytest.mark.parametrize(
        ("n", "expected"),
        [
            (0, "0"),
            (1, "1"),
            (12, "12"),
            (1234, "1,234"),
            (1000000, "1,000,000"),
        ],
    )
    def test_format(self, n: int, expected: str) -> None:
        assert fmt_count(n) == expected

    def test_negative(self) -> None:
        assert fmt_count(-1234) == "-1,234"


class TestFmtRunId:
    def test_long_uuid(self) -> None:
        assert fmt_run_id("a1b2c3d4e5f67890") == "a1b2c3d4…"

    def test_short_kept(self) -> None:
        assert fmt_run_id("abc") == "abc"

    def test_exactly_eight(self) -> None:
        assert fmt_run_id("a1b2c3d4") == "a1b2c3d4"

    def test_empty(self) -> None:
        assert fmt_run_id("") == "—"

    def test_none(self) -> None:
        assert fmt_run_id(None) == "—"


class TestFmtBand:
    @pytest.mark.parametrize(
        ("score", "band", "color"),
        [
            (0.0, "Critical", "red"),
            (15.0, "Critical", "red"),
            (30.0, "Critical", "red"),
            (30.1, "Poor", "orange"),
            (45.0, "Poor", "orange"),
            (60.0, "Poor", "orange"),
            (60.1, "Adequate", "yellow"),
            (75.0, "Adequate", "yellow"),
            (80.0, "Adequate", "yellow"),
            (80.1, "Strong", "green"),
            (90.0, "Strong", "green"),
            (100.0, "Strong", "green"),
        ],
    )
    def test_format(self, score: float, band: str, color: str) -> None:
        b, c = fmt_band(score)
        assert b == band
        assert c == color
