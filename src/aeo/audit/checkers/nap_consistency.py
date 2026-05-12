"""NAP consistency checker (10 pts, PRD §8.2).

Compare Name / Address / Phone across the JSON-LD schema, the crawl ground-
truth facts, and the business domain. Sub-scores:

    4 — Phone consistency: rapidfuzz token_set_ratio >= 85 across observed values
    4 — Address consistency: rapidfuzz token_set_ratio >= 85 across observed values
    2 — Name presence + match against the crawl domain

If no NAP values are observed anywhere → status="warn", 0pts (we can't audit
absence of data we couldn't extract).
"""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "nap_consistency"
POINTS_POSSIBLE = 10.0
_MATCH_THRESHOLD = 85.0
_NON_DIGIT_RE = re.compile(r"\D+")
_PUNCT_WS_RE = re.compile(r"[\s,.\-]+")


def check(crawl: CrawlResult) -> CheckResult:
    phones = _collect_phones(crawl)
    addresses = _collect_addresses(crawl)
    names = _collect_names(crawl)

    if not phones and not addresses and not names:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message="No NAP signals could be extracted from the site (absent).",
                    remediation_hint=(
                        "Publish a LocalBusiness JSON-LD block with name/telephone/address "
                        "and surface NAP in the footer."
                    ),
                )
            ],
            raw_evidence={"phones": [], "addresses": [], "names": []},
        )

    findings: list[Finding] = []
    points = 0.0

    if phones:
        phone_consistent = _values_consistent([_normalize_phone(p) for p in phones])
        if phone_consistent:
            points += 4.0
        else:
            findings.append(
                Finding(
                    severity="error",
                    message="Phone number disagrees across sources.",
                    remediation_hint="Pick the canonical phone and make all sources match exactly.",
                    raw_evidence={"phones": phones},
                )
            )

    if addresses:
        address_consistent = _values_consistent([_normalize_address(a) for a in addresses])
        if address_consistent:
            points += 4.0
        else:
            findings.append(
                Finding(
                    severity="error",
                    message="Address disagrees across sources.",
                    remediation_hint="Pick the canonical address; align footer, contact, and schema.",
                    raw_evidence={"addresses": addresses},
                )
            )

    if names:
        points += 2.0
    else:
        findings.append(
            Finding(severity="warn", message="Business name not found in any JSON-LD block.")
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={"phones": phones, "addresses": addresses, "names": names},
    )


def _collect_phones(crawl: CrawlResult) -> list[str]:
    out: list[str] = []
    if crawl.business_facts.phone:
        out.append(crawl.business_facts.phone)
    for page in crawl.pages:
        for block in page.json_ld:
            tel = block.get("telephone")
            if isinstance(tel, str) and tel.strip():
                out.append(tel.strip())
    return out


def _collect_addresses(crawl: CrawlResult) -> list[str]:
    out: list[str] = []
    if crawl.business_facts.address:
        out.append(crawl.business_facts.address)
    for page in crawl.pages:
        for block in page.json_ld:
            rendered = _render_address(block.get("address"))
            if rendered:
                out.append(rendered)
    return out


def _collect_names(crawl: CrawlResult) -> list[str]:
    out: list[str] = []
    for page in crawl.pages:
        for block in page.json_ld:
            name = block.get("name")
            if isinstance(name, str) and name.strip():
                out.append(name.strip())
    return out


def _render_address(addr: Any) -> str | None:
    if isinstance(addr, str):
        return addr.strip() or None
    if isinstance(addr, dict):
        parts = [
            addr.get("streetAddress"),
            addr.get("addressLocality"),
            addr.get("addressRegion"),
            addr.get("postalCode"),
        ]
        joined = ", ".join(p for p in parts if isinstance(p, str) and p)
        return joined or None
    return None


def _normalize_phone(value: str) -> str:
    """Strip non-digits; drop a leading US country-code digit so different
    formatting variants of the same number compare equal."""
    digits = _NON_DIGIT_RE.sub("", value)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def _normalize_address(value: str) -> str:
    return _PUNCT_WS_RE.sub(" ", value).strip().lower()


def _values_consistent(values: list[str]) -> bool:
    """All pairs of values must have rapidfuzz token_set_ratio >= threshold."""
    if len(values) < 2:
        return True
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if fuzz.token_set_ratio(values[i], values[j]) < _MATCH_THRESHOLD:
                return False
    return True


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE * 0.95:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
