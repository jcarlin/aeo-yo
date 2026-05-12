"""Shared canonicalization helpers for NAP-style comparisons.

Used by `audit.checkers.nap_consistency` (consistency-of-observed-values) and
`analyze.matcher` / `analyze.hallucination` (LLM-claim vs. ground-truth). The
two layers must agree on canonicalization, hence a single module.
"""

from __future__ import annotations

import re

_NON_DIGIT_RE = re.compile(r"\D+")
_PUNCT_WS_RE = re.compile(r"[\s,.\-]+")
_NAME_SUFFIX_RE = re.compile(
    r"\b(llc|inc|incorporated|co|corp|corporation|company|ltd|limited)\b\.?",
    flags=re.IGNORECASE,
)
_NAME_LEADING_ARTICLE_RE = re.compile(r"^the\s+", flags=re.IGNORECASE)
_MULTI_WS_RE = re.compile(r"\s+")


def normalize_phone(value: str) -> str:
    """Strip non-digits; drop a leading US country-code digit so different
    formatting variants of the same number compare equal."""
    digits = _NON_DIGIT_RE.sub("", value)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def normalize_address(value: str) -> str:
    """Lowercase, collapse punctuation/whitespace runs to single spaces, trim."""
    return _PUNCT_WS_RE.sub(" ", value).strip().lower()


def normalize_business_name(value: str) -> str:
    """Lowercase, strip common legal suffixes + a leading 'The ', collapse whitespace.

    Idempotent: `normalize_business_name(normalize_business_name(x)) == normalize_business_name(x)`.
    """
    cleaned = value.lower()
    cleaned = _NAME_LEADING_ARTICLE_RE.sub("", cleaned)
    cleaned = _NAME_SUFFIX_RE.sub("", cleaned)
    cleaned = _PUNCT_WS_RE.sub(" ", cleaned)
    cleaned = _MULTI_WS_RE.sub(" ", cleaned).strip()
    return cleaned
