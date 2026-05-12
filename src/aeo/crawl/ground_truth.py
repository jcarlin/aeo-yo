"""Ground-truth fact extraction from a single page's HTML.

Strategy:
    1. Parse JSON-LD blocks first — these are structured and unambiguous when
       present (e.g., a `LocalBusiness` schema with `telephone` + `address`).
    2. Then walk profile-defined CSS selectors over the rendered DOM and
       apply lightweight heuristics for phone/hours/address/services.
    3. Per PRD §8.1, every field is best-effort — Phase 4 hallucination
       detection handles the missing-data case explicitly.
"""

from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from aeo.crawl.platforms import GroundTruthSelectors, PlatformProfile
from aeo.types.business import BusinessFacts
from aeo.utils.text import normalize_whitespace

_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}")
_HOURS_KEYWORDS = re.compile(
    r"(mon|tue|wed|thu|fri|sat|sun|hours?|open|24[\s/-]?hours?)",
    re.IGNORECASE,
)
_DAY_RANGE_RE = re.compile(
    r"(?:Mo|Tu|We|Th|Fr|Sa|Su|Mon|Tue|Wed|Thu|Fri|Sat|Sun)",
    re.IGNORECASE,
)
_ADDRESS_HINT_RE = re.compile(
    r"\b\d{2,5}\s+\w[\w\s.,#'-]+(?:St|Ave|Blvd|Rd|Way|Ln|Dr|Ct|Pkwy|Hwy)\b\.?",
    re.IGNORECASE,
)


def extract_business_facts(*, html: str, profile: PlatformProfile) -> BusinessFacts:
    """Extract phone, address, hours, services for a single page."""
    soup = BeautifulSoup(html, "lxml")

    json_ld_facts = _facts_from_jsonld(soup)
    selector_facts = _facts_from_selectors(soup, profile.ground_truth_selectors)

    return BusinessFacts(
        phone=json_ld_facts.get("phone") or selector_facts.get("phone"),
        address=json_ld_facts.get("address") or selector_facts.get("address"),
        business_hours=json_ld_facts.get("business_hours") or selector_facts.get("business_hours"),
        services_listed=selector_facts.get("services_listed", []),
        years_in_business=None,
        email=json_ld_facts.get("email"),
    )


def _facts_from_jsonld(soup: BeautifulSoup) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for entry in _flatten_jsonld(data):
            if not isinstance(entry, dict):
                continue
            if "telephone" in entry and "phone" not in out:
                out["phone"] = str(entry["telephone"])
            if "address" in entry and "address" not in out:
                out["address"] = _format_jsonld_address(entry["address"])
            if "openingHours" in entry and "business_hours" not in out:
                hours = entry["openingHours"]
                out["business_hours"] = ", ".join(hours) if isinstance(hours, list) else str(hours)
            if "email" in entry and "email" not in out:
                out["email"] = str(entry["email"])
    return out


def _flatten_jsonld(data: Any) -> list[Any]:
    if isinstance(data, list):
        return [item for sub in data for item in _flatten_jsonld(sub)]
    if isinstance(data, dict):
        graph = data.get("@graph")
        if isinstance(graph, list):
            return [item for sub in graph for item in _flatten_jsonld(sub)]
        return [data]
    return []


def _format_jsonld_address(addr: Any) -> str:
    if isinstance(addr, str):
        return normalize_whitespace(addr)
    if isinstance(addr, dict):
        parts = [
            addr.get("streetAddress"),
            addr.get("addressLocality"),
            addr.get("addressRegion"),
            addr.get("postalCode"),
        ]
        return normalize_whitespace(", ".join(p for p in parts if p))
    return ""


def _facts_from_selectors(
    soup: BeautifulSoup,
    selectors: GroundTruthSelectors,
) -> dict[str, Any]:
    out: dict[str, Any] = {}

    phone = _first_phone_from_selectors(soup, selectors.phone_selectors)
    if phone:
        out["phone"] = phone

    address = _first_address_from_selectors(soup, selectors.address_selectors)
    if address:
        out["address"] = address

    hours = _first_hours_from_selectors(soup, selectors.hours_selectors)
    if hours:
        out["business_hours"] = hours

    services = _services_from_selectors(soup, selectors.services_selectors)
    if services:
        out["services_listed"] = services

    return out


def _first_phone_from_selectors(soup: BeautifulSoup, sels: list[str]) -> str | None:
    for sel in sels:
        for el in soup.select(sel):
            if isinstance(el, Tag) and el.name == "a":
                href = el.get("href") or ""
                if isinstance(href, str) and href.lower().startswith("tel:"):
                    return href[4:].strip()
            if not isinstance(el, Tag):
                continue
            text = normalize_whitespace(el.get_text(" "))
            match = _PHONE_RE.search(text)
            if match:
                return match.group(0).strip()
    return None


def _first_address_from_selectors(soup: BeautifulSoup, sels: list[str]) -> str | None:
    for sel in sels:
        for el in soup.select(sel):
            if not isinstance(el, Tag):
                continue
            text = normalize_whitespace(el.get_text(" "))
            match = _ADDRESS_HINT_RE.search(text)
            if match:
                start = match.start()
                snippet = text[start : start + 120]
                return normalize_whitespace(snippet.split("Phone")[0].split("Call")[0])
    return None


def _first_hours_from_selectors(soup: BeautifulSoup, sels: list[str]) -> str | None:
    seen: list[str] = []
    for sel in sels:
        for el in soup.select(sel):
            if not isinstance(el, Tag):
                continue
            text = normalize_whitespace(el.get_text(" "))
            for fragment in re.split(r"(?<=[.!])\s+", text):
                if "24 hours" in fragment.lower() or "24/7" in fragment.lower():
                    return normalize_whitespace(fragment)
                if _HOURS_KEYWORDS.search(fragment) and _DAY_RANGE_RE.search(fragment):
                    seen.append(fragment)
    return seen[0] if seen else None


def _services_from_selectors(soup: BeautifulSoup, sels: list[str]) -> list[str]:
    items: list[str] = []
    seen_text: set[str] = set()
    for sel in sels:
        for el in soup.select(sel):
            if not isinstance(el, Tag):
                continue
            text = normalize_whitespace(el.get_text(" "))
            if not text or len(text) > 200:
                continue
            if text.lower() in seen_text:
                continue
            seen_text.add(text.lower())
            items.append(text)
    return items
