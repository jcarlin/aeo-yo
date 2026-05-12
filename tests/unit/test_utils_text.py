"""Tests for utils.text helpers."""

from __future__ import annotations

import pytest

from aeo.utils.text import (
    normalize_phone,
    normalize_unicode,
    normalize_whitespace,
    sha256_hex,
    sha256_short,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("(303) 555-1234", "3035551234"),
        ("+1 303-555-1234", "13035551234"),
        ("303.555.1234", "3035551234"),
        ("  303 555 1234  ", "3035551234"),
        ("", ""),
    ],
)
def test_normalize_phone(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == expected


def test_normalize_whitespace() -> None:
    assert normalize_whitespace("  a\t\nb \n c  ") == "a b c"
    assert normalize_whitespace("") == ""


def test_normalize_unicode_nfkc() -> None:
    """Fullwidth Latin chars should NFKC-normalize to ASCII."""
    # Codepoints U+FF30 U+FF48 U+FF4F U+FF4E U+FF45 U+FF11 - intentionally non-ASCII.
    fullwidth = "Ｐｈｏｎｅ１"
    assert normalize_unicode(fullwidth) == "Phone1"


def test_sha256_short_stable() -> None:
    a = sha256_short("hello")
    b = sha256_short("hello")
    assert a == b
    assert len(a) == 16


def test_sha256_short_custom_length() -> None:
    assert len(sha256_short("hi", length=8)) == 8


def test_sha256_hex_accepts_str_and_bytes() -> None:
    assert sha256_hex("abc") == sha256_hex(b"abc")
    assert len(sha256_hex("abc")) == 64
