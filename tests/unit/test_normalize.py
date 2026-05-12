"""Coverage for `aeo.utils.normalize` (phase 4 extraction from nap_consistency)."""

from __future__ import annotations

import pytest

from aeo.utils.normalize import (
    normalize_address,
    normalize_business_name,
    normalize_phone,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        ("(555) 123-4567", "5551234567"),
        ("555-123-4567", "5551234567"),
        ("555.123.4567", "5551234567"),
        ("5551234567", "5551234567"),
        ("+1 555 123 4567", "5551234567"),
        ("1-555-123-4567", "5551234567"),
        ("1 (555) 123-4567", "5551234567"),
    ],
)
def test_normalize_phone_us_formats_compare_equal(value: str, expected: str) -> None:
    assert normalize_phone(value) == expected


def test_normalize_phone_keeps_extension_digits() -> None:
    # Extension digits get folded in (no separator) so two extensions of the
    # same line still hash differently; the goal is canonicalization, not
    # parser-grade routing.
    assert normalize_phone("555-123-4567 ext. 99") == "555123456799"


def test_normalize_phone_short_number_untouched() -> None:
    assert normalize_phone("11") == "11"


@pytest.mark.parametrize(
    "value,expected",
    [
        ("123 Main St, Denver, CO 80203", "123 main st denver co 80203"),
        ("123 Main St., Denver, CO  80203", "123 main st denver co 80203"),
        ("  123  Main St  ", "123 main st"),
        ("123-Main-St", "123 main st"),
    ],
)
def test_normalize_address_canonicalizes(value: str, expected: str) -> None:
    assert normalize_address(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        ("Acme Plumbing LLC", "acme plumbing"),
        ("Acme Plumbing, Inc.", "acme plumbing"),
        ("The Acme Co.", "acme"),
        ("ACME  PLUMBING", "acme plumbing"),
        ("Acme Plumbing Co", "acme plumbing"),
    ],
)
def test_normalize_business_name_strips_suffixes_and_articles(
    value: str, expected: str
) -> None:
    assert normalize_business_name(value) == expected


def test_normalize_business_name_idempotent() -> None:
    once = normalize_business_name("Acme Plumbing LLC")
    twice = normalize_business_name(once)
    assert once == twice
