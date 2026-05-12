"""Deterministic hallucination detector.

For each `ClaimType` the LLM might assert about the business under evaluation,
extract candidate values from the response text and compare them to ground
truth from the crawl. Mismatches surface as `Hallucination` rows.

Conservative on purpose: false-positive hallucinations end up in the agency
report ("ChatGPT thinks your phone is X") and embarrass the agency if they
turn out to be misreads. When in doubt, emit nothing — the LLM-as-judge
prompt (`judge.md`) sees the same response and can flag what we missed.

Severity policy:
- "high" — phone, address (revenue signal; misdirected customers don't
  convert)
- "medium" — hours, years (wasted trips, mild brand damage)
- "low" — services, email (embarrassing but rarely revenue-impacting)
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from aeo.types.analyze import Hallucination
from aeo.types.business import BusinessFacts
from aeo.types.simulate import ModelResponse
from aeo.utils.normalize import normalize_address, normalize_phone

# Matches plausible phone numbers from 7 to 13 digits with common separators,
# anchored on a leading digit (or '+1'). Looser than the 10-digit matcher
# regex because a hallucinated phone is often the wrong format too, and we
# want to catch "555-1234" (7-digit fixture from PLAN.md) just as readily
# as "(555) 123-4567".
_PHONE_LIKE_RE = re.compile(r"\+?\d(?:[-.\s()]?\d){6,12}")

# Captures the address-shaped chunk after an explicit marker. Keeps the
# capture under 100 chars so we don't slurp the rest of the sentence.
_ADDRESS_MARKER_RE = re.compile(
    r"(?:located\s+at|address[\s:]+is\s+|address[\s:]+|find\s+them\s+at|"
    r"they(?:'re| are)\s+(?:at|located\s+at))\s+([^.\n]{8,80})",
    flags=re.IGNORECASE,
)

# Captures "N years in business" / "N years of experience" / "N year history".
_YEARS_CLAIM_RE = re.compile(
    r"(\d{1,3})\s*(?:\+|\s)?\s*years?\s+(?:in\s+business|of\s+experience|history)",
    flags=re.IGNORECASE,
)

# Captures a service-list intro followed by a comma-separated list. We extract
# the listed services then compare each to the ground truth.
_SERVICES_INTRO_RE = re.compile(
    r"(?:they\s+offer|services\s+include|specializes?\s+in)[\s:]+([^.\n]{5,200})",
    flags=re.IGNORECASE,
)

_ADDRESS_FUZZY_THRESHOLD = 80.0
_SERVICE_FUZZY_THRESHOLD = 80.0


def detect(response: ModelResponse, facts: BusinessFacts) -> list[Hallucination]:
    """Return every `Hallucination` the deterministic checks find."""
    out: list[Hallucination] = []
    out.extend(_phone(response.response_text, facts.phone))
    out.extend(_address(response.response_text, facts.address))
    out.extend(_years(response.response_text, facts.years_in_business))
    out.extend(_services(response.response_text, facts.services_listed))
    return out


def _phone(response_text: str, ground_truth: str | None) -> list[Hallucination]:
    if not ground_truth:
        return []
    target = normalize_phone(ground_truth)
    if not target:
        return []
    seen_claims: set[str] = set()
    out: list[Hallucination] = []
    for raw in _PHONE_LIKE_RE.findall(response_text):
        normalized = normalize_phone(raw)
        if len(normalized) < 7:
            continue
        if normalized == target:
            continue
        # Reject overlap so a 7-digit target (e.g. "5551234") doesn't fire on
        # a 10-digit claim ending in the same 7 digits, and vice versa.
        if normalized in target or target in normalized:
            continue
        if normalized in seen_claims:
            continue
        seen_claims.add(normalized)
        out.append(
            Hallucination(
                claim_type="phone",
                llm_claim=raw.strip(),
                ground_truth=ground_truth,
                severity="high",
            )
        )
    return out


def _address(response_text: str, ground_truth: str | None) -> list[Hallucination]:
    if not ground_truth:
        return []
    target = normalize_address(ground_truth)
    if not target:
        return []
    out: list[Hallucination] = []
    for claim in _ADDRESS_MARKER_RE.findall(response_text):
        claim_norm = normalize_address(claim)
        if not claim_norm:
            continue
        score = fuzz.token_set_ratio(claim_norm, target)
        if score < _ADDRESS_FUZZY_THRESHOLD:
            out.append(
                Hallucination(
                    claim_type="address",
                    llm_claim=claim.strip(),
                    ground_truth=ground_truth,
                    severity="high",
                )
            )
    return out


def _years(response_text: str, ground_truth: int | None) -> list[Hallucination]:
    if ground_truth is None:
        return []
    out: list[Hallucination] = []
    for raw in _YEARS_CLAIM_RE.findall(response_text):
        claimed = int(raw)
        if claimed == ground_truth:
            continue
        out.append(
            Hallucination(
                claim_type="years",
                llm_claim=f"{claimed} years",
                ground_truth=f"{ground_truth} years",
                severity="medium",
            )
        )
    return out


def _services(
    response_text: str, ground_truth: list[str]
) -> list[Hallucination]:
    if not ground_truth:
        return []
    truth_lower = [s.lower().strip() for s in ground_truth]
    out: list[Hallucination] = []
    for intro_capture in _SERVICES_INTRO_RE.findall(response_text):
        # Split on commas / `and` to get the claimed services.
        claimed_chunks = re.split(r",|\band\b", intro_capture)
        for raw in claimed_chunks:
            claim = raw.strip().rstrip(".").lower()
            if len(claim) < 3:
                continue
            best = max(
                (fuzz.token_set_ratio(claim, t) for t in truth_lower), default=0
            )
            if best < _SERVICE_FUZZY_THRESHOLD:
                out.append(
                    Hallucination(
                        claim_type="services",
                        llm_claim=raw.strip().rstrip("."),
                        ground_truth=", ".join(ground_truth),
                        severity="low",
                    )
                )
    return out


__all__ = ["detect"]
