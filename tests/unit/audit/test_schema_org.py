"""Audit checker: schema.org JSON-LD (15 pts).

We inspect json_ld blocks across crawled pages for a LocalBusiness or one of
its known subtypes (Plumber, Dentist, HVACBusiness, LegalService, ...).

Scoring (sums to 15):
    5 — at least one LocalBusiness-or-subtype JSON-LD block present
    5 — required NAP fields populated (name + telephone + address) — full 5
        when all three present; 2.5 when 2 of 3; 0 when fewer
    2.5 — openingHours present
    2.5 — geo (geo / address postal coords) or addressLocality present
"""

from __future__ import annotations

import math

from aeo.audit.checkers import schema_org

from .conftest import make_crawl, make_page


def test_no_jsonld_fails() -> None:
    page = make_page(json_ld=[])
    result = schema_org.check(make_crawl(pages=[page]))
    assert result.checker_id == "schema_org"
    assert result.points_possible == 15.0
    assert result.points_earned == 0.0
    assert result.status == "fail"
    assert any(
        "local" in f.message.lower() or "schema" in f.message.lower() for f in result.findings
    )


def test_unrelated_jsonld_fails() -> None:
    page = make_page(json_ld=[{"@type": "WebSite", "name": "Acme"}])
    result = schema_org.check(make_crawl(pages=[page]))
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_localbusiness_minimal_partial() -> None:
    page = make_page(json_ld=[{"@type": "LocalBusiness", "name": "Acme"}])
    result = schema_org.check(make_crawl(pages=[page]))
    # Type present (5), only 1 of 3 NAP, no hours, no geo
    assert math.isclose(result.points_earned, 5.0)
    assert result.status == "fail"


def test_localbusiness_with_two_of_three_nap() -> None:
    page = make_page(
        json_ld=[
            {
                "@type": "LocalBusiness",
                "name": "Acme",
                "telephone": "+13035550100",
            }
        ]
    )
    result = schema_org.check(make_crawl(pages=[page]))
    # Type(5) + 2 of 3 NAP(2.5) = 7.5
    assert math.isclose(result.points_earned, 7.5)


def test_plumber_subtype_full_score() -> None:
    page = make_page(
        json_ld=[
            {
                "@type": "Plumber",
                "name": "Acme Plumbing",
                "telephone": "+13035550100",
                "address": {
                    "streetAddress": "1 Main",
                    "addressLocality": "Denver",
                    "postalCode": "80202",
                },
                "openingHours": "Mo-Fr 08:00-18:00",
                "geo": {"latitude": 39.7, "longitude": -105.0},
            }
        ]
    )
    result = schema_org.check(make_crawl(pages=[page]))
    assert math.isclose(result.points_earned, 15.0)
    assert result.status == "pass"


def test_localbusiness_array_type() -> None:
    page = make_page(
        json_ld=[
            {
                "@type": ["LocalBusiness", "Plumber"],
                "name": "Acme",
                "telephone": "+13035550100",
                "address": "1 Main St, Denver, CO",
            }
        ]
    )
    result = schema_org.check(make_crawl(pages=[page]))
    # Type(5) + 3 NAP(5) + locality from address string (2.5) = 12.5
    assert math.isclose(result.points_earned, 12.5)


def test_geo_via_address_locality_only_extra_credit() -> None:
    page = make_page(
        json_ld=[
            {
                "@type": "LocalBusiness",
                "name": "Acme",
                "telephone": "+13035550100",
                "address": {"streetAddress": "1 Main", "addressLocality": "Denver"},
            }
        ]
    )
    result = schema_org.check(make_crawl(pages=[page]))
    # Type(5) + 3 NAP(5) + locality(2.5) = 12.5; no hours, no explicit geo
    assert math.isclose(result.points_earned, 12.5)


def test_multiple_pages_first_qualifying_block_used() -> None:
    homepage = make_page(url="https://x.com/", json_ld=[])
    contact = make_page(
        url="https://x.com/contact",
        json_ld=[
            {
                "@type": "Plumber",
                "name": "Acme",
                "telephone": "+13035550100",
                "address": "1 Main, Denver, CO",
                "openingHours": "Mo-Fr 08:00-18:00",
            }
        ],
    )
    result = schema_org.check(make_crawl(pages=[homepage, contact]))
    # Type(5) + 3 NAP(5) + hours(2.5) + locality(2.5) = 15
    assert math.isclose(result.points_earned, 15.0)
    assert result.status == "pass"


def test_non_string_non_list_type_does_not_match() -> None:
    """`@type` that is neither a string nor a list (e.g., a dict) is not a match."""
    page = make_page(
        json_ld=[
            {"@type": {"nested": "LocalBusiness"}, "name": "Acme"},
            {"@type": 42, "name": "Other"},
        ]
    )
    result = schema_org.check(make_crawl(pages=[page]))
    assert result.points_earned == 0.0
    assert result.status == "fail"


def test_constants_match_checker_module() -> None:
    assert schema_org.CHECKER_ID == "schema_org"
    assert schema_org.POINTS_POSSIBLE == 15.0
