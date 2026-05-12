"""Heuristic matcher: did the business appear in the LLM response?

Feeds the LLM judge four signals — name fuzzy-match score plus three boolean
signals for URL / phone / address presence. The judge uses these alongside
its own reading of the response; high signals don't force `appeared=true` and
low signals don't force `appeared=false`.

Phone normalization is shared with `audit.checkers.nap_consistency` via
`aeo.utils.normalize` — they must agree on canonicalization (CLAUDE.md §6.D).
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from aeo.types.analyze import MatchResult
from aeo.types.business import BusinessFacts, BusinessProfile
from aeo.types.simulate import ModelResponse
from aeo.utils.normalize import (
    normalize_address,
    normalize_business_name,
    normalize_phone,
)

# Generous US phone matcher. Captures `+1 555-123-4567`, `(555) 123-4567`,
# `555.123.4567`, bare `5551234567`. Each match is normalized then compared
# digit-for-digit.
_PHONE_RE = re.compile(
    r"\+?1?[\s.\-]*\(?(\d{3})\)?[\s.\-]*(\d{3})[\s.\-]*(\d{4})"
)
_ADDRESS_WORD_THRESHOLD = 60.0


def match(
    response: ModelResponse,
    business: BusinessProfile,
    facts: BusinessFacts,
) -> MatchResult:
    """Run the four heuristic checks and return a `MatchResult`."""
    return MatchResult(
        name_match_score=_name_score(response.response_text, business.name),
        url_match=_url_match(response, business.domain),
        phone_match=_phone_match(response.response_text, _pick_phone(business, facts)),
        address_match=_address_match(
            response.response_text, _pick_address(business, facts)
        ),
    )


def _pick_phone(business: BusinessProfile, facts: BusinessFacts) -> str | None:
    return business.phone or facts.phone


def _pick_address(business: BusinessProfile, facts: BusinessFacts) -> str | None:
    return business.address or facts.address


def _name_score(response_text: str, business_name: str) -> float:
    """`token_set_ratio` on normalized values. Set semantics handle the
    common case where the business name's tokens appear anywhere in the
    response, even non-adjacent."""
    name_norm = normalize_business_name(business_name)
    if not name_norm:
        return 0.0
    response_norm = normalize_business_name(response_text)
    return float(fuzz.token_set_ratio(name_norm, response_norm))


def _url_match(response: ModelResponse, domain: str) -> bool:
    """True if any citation URL or the response text references the domain."""
    needle = domain.lower().removeprefix("www.")
    for citation in response.citations:
        if citation.url and needle in citation.url.lower():
            return True
    return needle in response.response_text.lower()


def _phone_match(response_text: str, business_phone: str | None) -> bool:
    if not business_phone:
        return False
    target = normalize_phone(business_phone)
    if not target:
        return False
    for parts in _PHONE_RE.findall(response_text):
        candidate = normalize_phone("".join(parts))
        if candidate == target:
            return True
    return False


def _address_match(response_text: str, business_address: str | None) -> bool:
    """Anchor on a digit token (street number / zip) plus fuzzy match on the
    word portion. Without an anchor, a stray city name in the response would
    score high enough to look like an address mention — and that's noise."""
    if not business_address:
        return False
    address_norm = normalize_address(business_address)
    if not address_norm:
        return False
    response_norm = normalize_address(response_text)
    addr_tokens = address_norm.split()
    digit_tokens = {t for t in addr_tokens if any(c.isdigit() for c in t)}
    if not digit_tokens:
        return fuzz.token_set_ratio(address_norm, response_norm) >= 85.0
    response_tokens = set(response_norm.split())
    if not response_tokens & digit_tokens:
        return False
    word_part = " ".join(t for t in addr_tokens if t not in digit_tokens)
    return fuzz.token_set_ratio(word_part, response_norm) >= _ADDRESS_WORD_THRESHOLD


__all__ = ["match"]
