"""Text normalization helpers — phone, whitespace, hashing."""

from __future__ import annotations

import hashlib
import re
import unicodedata

_PHONE_DIGITS = re.compile(r"\D+")
_WHITESPACE = re.compile(r"\s+")


def normalize_phone(value: str) -> str:
    """Return digits-only phone string (no country prefix logic).

    "(303) 555-1234" -> "3035551234"
    "+1 303-555-1234" -> "13035551234"
    """
    return _PHONE_DIGITS.sub("", value)


def normalize_whitespace(value: str) -> str:
    """Collapse runs of whitespace into a single space; strip ends."""
    return _WHITESPACE.sub(" ", value).strip()


def normalize_unicode(value: str) -> str:
    """NFKC normalize and strip control chars (for matching/hashing)."""
    cleaned = unicodedata.normalize("NFKC", value)
    return "".join(c for c in cleaned if unicodedata.category(c)[0] != "C")


def sha256_short(value: str, length: int = 16) -> str:
    """Stable short hash (hex) for filenames and dedup keys."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def sha256_hex(value: str | bytes) -> str:
    """Full sha256 hex digest."""
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()
