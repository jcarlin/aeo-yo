"""Audit checker: NAP consistency (10 pts).

Compare Name / Address / Phone across pages and the JSON-LD schema. Each
signal is averaged across all crawled values, then mapped to points:

    Phone consistency: 4 pts
    Address consistency: 4 pts
    Name presence + matching: 2 pts

Phone & address consistency uses rapidfuzz token_set_ratio; ≥85 → consistent.
If no NAP values found at all → warn with 0 pts (can't audit absence).
"""

from __future__ import annotations

import math

from aeo.audit.checkers import nap_consistency
from aeo.types.business import BusinessFacts

from .conftest import make_crawl, make_page


def test_no_nap_signals_warns() -> None:
    page = make_page(json_ld=[])
    result = nap_consistency.check(make_crawl(pages=[page], business_facts=BusinessFacts()))
    assert result.checker_id == "nap_consistency"
    assert result.points_possible == 10.0
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert any(
        "no nap" in f.message.lower() or "absent" in f.message.lower() for f in result.findings
    )


def test_consistent_nap_across_sources_full_score() -> None:
    schema = {
        "@type": "LocalBusiness",
        "name": "Acme Plumbing",
        "telephone": "+1-303-555-0142",
        "address": {
            "streetAddress": "1820 Welton St",
            "addressLocality": "Denver",
            "addressRegion": "CO",
        },
    }
    page = make_page(json_ld=[schema])
    facts = BusinessFacts(
        phone="(303) 555-0142",
        address="1820 Welton St, Denver, CO",
    )
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acmeplumbing.example")
    )
    assert math.isclose(result.points_earned, 10.0)
    assert result.status == "pass"


def test_phone_mismatch_loses_phone_subscore() -> None:
    schema = {
        "@type": "LocalBusiness",
        "name": "Acme Plumbing",
        "telephone": "+1-303-555-0142",
        "address": "1820 Welton St, Denver, CO",
    }
    page = make_page(json_ld=[schema])
    # Different phone number ground truth.
    facts = BusinessFacts(phone="(303) 555-9999", address="1820 Welton St, Denver, CO")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    # name(2) + address(4) + phone(0) = 6
    assert math.isclose(result.points_earned, 6.0)
    assert any("phone" in f.message.lower() for f in result.findings)


def test_address_mismatch_loses_address_subscore() -> None:
    schema = {
        "@type": "LocalBusiness",
        "name": "Acme Plumbing",
        "telephone": "+1-303-555-0142",
        "address": "1820 Welton St, Denver, CO",
    }
    page = make_page(json_ld=[schema])
    facts = BusinessFacts(phone="(303) 555-0142", address="9999 Different Pl, Boulder, CO")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    # name(2) + address(0) + phone(4) = 6
    assert math.isclose(result.points_earned, 6.0)
    assert any("address" in f.message.lower() for f in result.findings)


def test_only_one_phone_source_consistent_by_default() -> None:
    """If we only have one phone value to compare against, it's vacuously consistent."""
    page = make_page(json_ld=[])
    facts = BusinessFacts(phone="(303) 555-0142", address="1820 Welton St, Denver, CO")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    # name absent(0) + phone(4) + address(4) = 8
    assert math.isclose(result.points_earned, 8.0)


def test_phone_formats_treated_as_equal() -> None:
    """rapidfuzz token_set_ratio normalizes formatting differences."""
    schema = {
        "@type": "LocalBusiness",
        "name": "Acme",
        "telephone": "303.555.0142",
    }
    page = make_page(json_ld=[schema])
    facts = BusinessFacts(phone="+1 (303) 555-0142")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    # name(2) + phone(4) + no address = 6
    assert math.isclose(result.points_earned, 6.0)


def test_address_only_no_phones_no_names_lands_in_fail_band() -> None:
    """Skips the phones branch entirely; lone address signal -> 4 pts -> fail band."""
    page = make_page(json_ld=[])
    facts = BusinessFacts(address="1820 Welton St, Denver, CO")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    assert math.isclose(result.points_earned, 4.0)
    assert result.status == "fail"


def test_non_string_telephone_and_name_ignored() -> None:
    """JSON-LD with non-string `telephone`/`name` values is silently skipped."""
    schema = {
        "@type": "LocalBusiness",
        "name": 123,
        "telephone": ["303-555-0100"],
    }
    page = make_page(json_ld=[schema])
    facts = BusinessFacts(phone="(303) 555-0100", address="1820 Welton St, Denver, CO")
    result = nap_consistency.check(
        make_crawl(pages=[page], business_facts=facts, domain="acme.example")
    )
    # Non-string name/phone in JSON-LD are ignored; only ground-truth phone+address remain.
    # phone(4) + address(4) + name(0, missing) = 8
    assert math.isclose(result.points_earned, 8.0)


def test_constants_match_checker_module() -> None:
    assert nap_consistency.CHECKER_ID == "nap_consistency"
    assert nap_consistency.POINTS_POSSIBLE == 10.0
