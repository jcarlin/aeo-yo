"""Ground-truth extraction (`aeo.crawl.ground_truth`).

Per PRD §8.1: phone, address, hours, services extracted from per-platform
selectors. Phase 4 hallucination detection compares LLM claims against this.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aeo.crawl import ground_truth, platforms

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sites"


@pytest.mark.parametrize(
    ("fixture", "expected_phone_digits", "address_substr", "min_services"),
    [
        ("wordpress", "3035550142", "1820 Welton", 5),
        ("wix", "7205550199", "2400 S Peoria", 5),
        ("squarespace", "3035550175", "3025 Pearl", 5),
        ("webflow", "9705550188", "425 W Mountain", 5),
        ("duda", "3035550204", "1801 California", 5),
        ("raw_html", "3035550167", "7100 W Colfax", 5),
        ("react_spa", "7205550212", "235 Fillmore", 5),
    ],
)
def test_extract_business_facts_per_platform(
    fixture: str,
    expected_phone_digits: str,
    address_substr: str,
    min_services: int,
) -> None:
    html = (FIXTURES / fixture / "index.html").read_text(encoding="utf-8")
    platform_id = platforms.detect_platform(html=html)
    profile = platforms.load_profiles()[platform_id]

    facts = ground_truth.extract_business_facts(html=html, profile=profile)

    assert facts.phone is not None, f"{fixture}: no phone extracted"
    digits = "".join(ch for ch in facts.phone if ch.isdigit())
    assert digits.endswith(expected_phone_digits), f"{fixture}: phone {facts.phone!r}"
    assert facts.address is not None
    assert address_substr.lower() in facts.address.lower(), f"{fixture}: address {facts.address!r}"
    assert len(facts.services_listed) >= min_services, (
        f"{fixture}: {len(facts.services_listed)} services"
    )


def test_jsonld_phone_preferred_when_available() -> None:
    """The wordpress fixture has both an `a[href^=tel:]` link and JSON-LD —
    JSON-LD is preferred because it is structured and unambiguous."""
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    profile = platforms.load_profiles()["wordpress"]
    facts = ground_truth.extract_business_facts(html=html, profile=profile)
    # JSON-LD value is "+1-303-555-0142"; digits-only ends in expected number.
    digits = "".join(ch for ch in (facts.phone or "") if ch.isdigit())
    assert digits.endswith("3035550142")


def test_extract_business_hours_when_present() -> None:
    html = (FIXTURES / "wordpress" / "index.html").read_text(encoding="utf-8")
    profile = platforms.load_profiles()["wordpress"]
    facts = ground_truth.extract_business_facts(html=html, profile=profile)
    assert facts.business_hours is not None
    assert "Mo" in facts.business_hours or "Mon" in facts.business_hours


def test_returns_empty_facts_when_html_has_no_signals() -> None:
    html = "<!DOCTYPE html><html><body><h1>nothing here</h1></body></html>"
    profile = platforms.load_profiles()["raw_html"]
    facts = ground_truth.extract_business_facts(html=html, profile=profile)
    assert facts.phone is None
    assert facts.address is None
    assert facts.services_listed == []
