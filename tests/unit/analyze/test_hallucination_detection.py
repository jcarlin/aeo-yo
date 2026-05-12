"""Deterministic hallucination detector.

Planted-fixture coverage of every ClaimType the detector supports. The
single-most-important gate is the phone-mismatch case from PLAN.md (line
466): `BusinessFacts(phone="555-1234")` + a response that claims a different
phone must produce exactly one `Hallucination` row with `claim_type="phone"`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aeo.analyze.hallucination import detect
from aeo.types.business import BusinessFacts
from aeo.types.simulate import ModelResponse


def _response(text: str) -> ModelResponse:
    return ModelResponse(
        model_id="claude-sonnet-4-6",
        provider="anthropic",
        query="best plumber in Denver",
        query_hash="deadbeef",
        response_text=text,
        citations=[],
        grounded=False,
        input_tokens=100,
        output_tokens=100,
        cost_usd=Decimal("0.001"),
        latency_ms=10,
        raw_response_path=Path("/tmp/x.json"),
        run_at=datetime.now(UTC),
        raw={},
    )


# -------- phone (the headline upsell signal) --------


def test_phone_hallucination_planted_fixture() -> None:
    """PLAN.md line 466 planted fixture: a wrong phone in the response."""
    facts = BusinessFacts(phone="555-1234")
    response = _response("their number is 555-0000")
    halls = detect(response, facts)
    phone_halls = [h for h in halls if h.claim_type == "phone"]
    assert len(phone_halls) == 1
    assert phone_halls[0].severity == "high"
    assert "5550000" in phone_halls[0].llm_claim.replace("-", "").replace(" ", "")
    assert phone_halls[0].ground_truth == "555-1234"


def test_phone_no_hallucination_when_correct_phone_in_response() -> None:
    facts = BusinessFacts(phone="555-123-4567")
    response = _response("call them at (555) 123-4567 today")
    halls = detect(response, facts)
    assert [h for h in halls if h.claim_type == "phone"] == []


def test_phone_no_hallucination_when_ground_truth_missing() -> None:
    facts = BusinessFacts(phone=None)
    response = _response("call them at 555-1234 today")
    halls = detect(response, facts)
    assert [h for h in halls if h.claim_type == "phone"] == []


def test_phone_detects_full_10_digit_format() -> None:
    facts = BusinessFacts(phone="555-123-4567")
    response = _response("dial 555-999-9999 to reach Acme")
    halls = detect(response, facts)
    phone_halls = [h for h in halls if h.claim_type == "phone"]
    assert len(phone_halls) == 1


# -------- address --------


def test_address_hallucination_when_claim_disagrees() -> None:
    facts = BusinessFacts(address="123 Main St, Denver, CO 80203")
    response = _response("They're located at 999 Other Ave, Aurora, CO 80012.")
    halls = detect(response, facts)
    addr_halls = [h for h in halls if h.claim_type == "address"]
    assert len(addr_halls) == 1
    assert addr_halls[0].severity == "high"


def test_address_no_hallucination_when_claim_matches() -> None:
    facts = BusinessFacts(address="123 Main St, Denver, CO 80203")
    response = _response("Their address is 123 Main St, Denver, CO 80203.")
    halls = detect(response, facts)
    assert [h for h in halls if h.claim_type == "address"] == []


# -------- years in business --------


def test_years_hallucination_when_claim_disagrees() -> None:
    facts = BusinessFacts(years_in_business=20)
    response = _response("Acme has 40 years in business serving Denver.")
    halls = detect(response, facts)
    year_halls = [h for h in halls if h.claim_type == "years"]
    assert len(year_halls) == 1
    assert year_halls[0].severity == "medium"


def test_years_no_hallucination_when_claim_matches() -> None:
    facts = BusinessFacts(years_in_business=20)
    response = _response("With 20 years in business they know plumbing.")
    halls = detect(response, facts)
    assert [h for h in halls if h.claim_type == "years"] == []


def test_years_no_hallucination_when_ground_truth_missing() -> None:
    facts = BusinessFacts(years_in_business=None)
    response = _response("Acme has 30 years in business.")
    halls = detect(response, facts)
    assert [h for h in halls if h.claim_type == "years"] == []


# -------- aggregate behavior --------


def test_detect_returns_empty_list_when_no_claims() -> None:
    facts = BusinessFacts(phone="555-1234", address="123 Main St", years_in_business=20)
    response = _response("Acme Plumbing is a reputable plumber in Denver.")
    assert detect(response, facts) == []


def test_detect_multiple_claim_types_simultaneously() -> None:
    facts = BusinessFacts(
        phone="555-1234",
        address="123 Main St, Denver, CO 80203",
        years_in_business=20,
    )
    response = _response(
        "Call them at 555-9999. Located at 999 Other Ave, Aurora. "
        "They have 50 years in business."
    )
    halls = detect(response, facts)
    types = {h.claim_type for h in halls}
    assert "phone" in types
    assert "address" in types
    assert "years" in types
