"""Heuristic matcher: name / URL / phone / address signals.

Table-driven coverage of the five phone formats the plan calls out, plus
URL/domain variants and address punctuation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from aeo.analyze.matcher import match
from aeo.types.business import BusinessFacts, BusinessProfile, Location
from aeo.types.simulate import Citation, ModelResponse


def _response(text: str, citations: list[Citation] | None = None) -> ModelResponse:
    return ModelResponse(
        model_id="claude-sonnet-4-6",
        provider="anthropic",
        query="best plumber in Denver",
        query_hash="deadbeef",
        response_text=text,
        citations=citations or [],
        grounded=bool(citations),
        input_tokens=100,
        output_tokens=100,
        cost_usd=Decimal("0.001"),
        latency_ms=10,
        raw_response_path=Path("/tmp/x.json"),
        run_at=datetime.now(UTC),
        raw={},
    )


def _biz(
    name: str = "Acme Plumbing",
    domain: str = "acme-plumbing.com",
    phone: str | None = "555-123-4567",
    address: str | None = "123 Main St, Denver, CO 80203",
) -> BusinessProfile:
    return BusinessProfile(
        domain=domain,
        name=name,
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        phone=phone,
        address=address,
    )


def _facts(
    phone: str | None = "555-123-4567",
    address: str | None = "123 Main St, Denver, CO 80203",
) -> BusinessFacts:
    return BusinessFacts(phone=phone, address=address)


# -------- name matching --------


@pytest.mark.parametrize(
    "variant,min_score",
    [
        ("Acme Plumbing is great", 85.0),
        ("ACME PLUMBING serves Denver", 85.0),
        ("Acme  Plumbing LLC is a top plumber", 85.0),
        ("the acme plumbing co provides hvac", 85.0),
    ],
)
def test_name_match_score_high_when_business_name_present(
    variant: str, min_score: float
) -> None:
    result = match(_response(variant), _biz(), _facts())
    assert result.name_match_score >= min_score, (
        f"{variant!r} should score >= {min_score} (got {result.name_match_score})"
    )


def test_name_match_score_low_when_business_absent() -> None:
    response = _response("Joe's Plumbing serves Denver well")
    result = match(response, _biz(), _facts())
    assert result.name_match_score < 85.0


# -------- URL matching --------


@pytest.mark.parametrize(
    "variant",
    [
        "Check https://acme-plumbing.com for hours",
        "see http://acme-plumbing.com",
        "visit www.acme-plumbing.com",
        "their site is acme-plumbing.com",
    ],
)
def test_url_match_detects_domain_variants_in_response_text(variant: str) -> None:
    result = match(_response(variant), _biz(), _facts())
    assert result.url_match is True


def test_url_match_detects_citation_url() -> None:
    citation = Citation(
        url="https://acme-plumbing.com/services", title="Services", snippet="", rank=1
    )
    result = match(_response("see the linked page", [citation]), _biz(), _facts())
    assert result.url_match is True


def test_url_match_false_when_domain_absent() -> None:
    result = match(_response("see joes-plumbing.com"), _biz(), _facts())
    assert result.url_match is False


# -------- phone matching (≥5 formats) --------


@pytest.mark.parametrize(
    "variant",
    [
        "Call them at 555-123-4567 today",
        "Phone: (555) 123-4567",
        "Reach them at 555.123.4567",
        "Just dial 5551234567",
        "Their number is +1 555 123 4567",
        "1-555-123-4567 is the main line",
        "Phone 1 (555) 123-4567 anytime",
    ],
)
def test_phone_match_detects_all_us_formats(variant: str) -> None:
    result = match(_response(variant), _biz(), _facts())
    assert result.phone_match is True, f"failed for variant: {variant!r}"


def test_phone_match_false_when_phone_absent() -> None:
    result = match(_response("Call them today"), _biz(), _facts())
    assert result.phone_match is False


def test_phone_match_false_when_wrong_phone() -> None:
    result = match(_response("Call 555-000-0000"), _biz(), _facts())
    assert result.phone_match is False


def test_phone_match_handles_none_business_phone() -> None:
    biz = _biz(phone=None)
    facts = _facts(phone=None)
    result = match(_response("Call 555-123-4567"), biz, facts)
    assert result.phone_match is False


# -------- address matching --------


@pytest.mark.parametrize(
    "variant",
    [
        "They're at 123 Main St, Denver, CO 80203",
        "Located at 123 Main Street, Denver, Colorado",
        "Address: 123 Main St., Denver, CO 80203",
    ],
)
def test_address_match_handles_punctuation_variants(variant: str) -> None:
    result = match(_response(variant), _biz(), _facts())
    assert result.address_match is True, f"failed for variant: {variant!r}"


def test_address_match_false_when_address_absent() -> None:
    result = match(_response("Located somewhere in Denver"), _biz(), _facts())
    assert result.address_match is False


def test_address_match_handles_none() -> None:
    biz = _biz(address=None)
    facts = _facts(address=None)
    result = match(_response("123 Main St, Denver, CO"), biz, facts)
    assert result.address_match is False
