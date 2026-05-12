"""schema.org JSON-LD checker (15 pts, PRD §8.2).

Inspects every JSON-LD block across crawled pages for a LocalBusiness (or
known subtype). Scoring sums to 15:

     5 — at least one LocalBusiness-or-subtype block
     5 — required NAP populated (name, telephone, address):
            3 of 3 →  5
            2 of 3 →  2.5
            else  →  0
    2.5 — openingHours present
    2.5 — geo coords present OR address has addressLocality (or any locality text)
"""

from __future__ import annotations

from typing import Any

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "schema_org"
POINTS_POSSIBLE = 15.0

LOCAL_BUSINESS_TYPES: frozenset[str] = frozenset(
    {
        "LocalBusiness",
        "Plumber",
        "Dentist",
        "HVACBusiness",
        "LegalService",
        "Attorney",
        "Restaurant",
        "AutoRepair",
        "Electrician",
        "RoofingContractor",
        "GeneralContractor",
        "HomeAndConstructionBusiness",
        "ProfessionalService",
        "Store",
        "FinancialService",
        "MedicalBusiness",
        "MedicalClinic",
        "DentalClinic",
        "ChildCare",
        "RealEstateAgent",
        "TravelAgency",
        "LodgingBusiness",
        "FoodEstablishment",
    }
)


def check(crawl: CrawlResult) -> CheckResult:
    block = _first_localbusiness_block(crawl)
    if block is None:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="No LocalBusiness (or subtype) JSON-LD block found.",
                    remediation_hint=(
                        "Add a LocalBusiness JSON-LD block (or a vertical subtype like "
                        "Plumber/Dentist/HVACBusiness) to the homepage <head>, populated "
                        "with name, telephone, address, openingHours, and geo."
                    ),
                )
            ],
            raw_evidence={"localbusiness_present": False},
        )

    findings: list[Finding] = []
    points = 5.0  # type present

    has_name = bool(block.get("name"))
    has_phone = bool(block.get("telephone"))
    has_address = bool(block.get("address"))
    nap_count = sum([has_name, has_phone, has_address])
    if nap_count == 3:
        points += 5.0
    elif nap_count == 2:
        points += 2.5
        findings.append(_missing_nap_finding(has_name, has_phone, has_address))
    else:
        findings.append(_missing_nap_finding(has_name, has_phone, has_address))

    has_hours = bool(block.get("openingHours"))
    if has_hours:
        points += 2.5
    else:
        findings.append(
            Finding(
                severity="warn",
                message="LocalBusiness JSON-LD has no openingHours.",
                remediation_hint='Add `"openingHours": "Mo-Fr 08:00-18:00"` (or similar).',
            )
        )

    if _has_geo_or_locality(block):
        points += 2.5
    else:
        findings.append(
            Finding(
                severity="warn",
                message="LocalBusiness JSON-LD has no geo or address locality.",
                remediation_hint=(
                    'Add `"geo": {"latitude": ..., "longitude": ...}` or '
                    '`"address.addressLocality": "<City>"`.'
                ),
            )
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=_status_from_points(points),
        findings=findings,
        raw_evidence={
            "localbusiness_present": True,
            "has_name": has_name,
            "has_phone": has_phone,
            "has_address": has_address,
            "has_openingHours": has_hours,
            "has_geo_or_locality": _has_geo_or_locality(block),
        },
    )


def _first_localbusiness_block(crawl: CrawlResult) -> dict[str, Any] | None:
    for page in crawl.pages:
        for block in page.json_ld:
            if _is_localbusiness_type(block.get("@type")):
                return block
    return None


def _is_localbusiness_type(value: Any) -> bool:
    if isinstance(value, str):
        return value in LOCAL_BUSINESS_TYPES
    if isinstance(value, list):
        return any(isinstance(v, str) and v in LOCAL_BUSINESS_TYPES for v in value)
    return False


def _missing_nap_finding(has_name: bool, has_phone: bool, has_address: bool) -> Finding:
    missing = [
        name
        for name, present in (
            ("name", has_name),
            ("telephone", has_phone),
            ("address", has_address),
        )
        if not present
    ]
    return Finding(
        severity="error",
        message=f"LocalBusiness JSON-LD is missing NAP fields: {', '.join(missing)}.",
        remediation_hint="Populate name, telephone, and address with the canonical NAP.",
        raw_evidence={"missing": missing},
    )


def _has_geo_or_locality(block: dict[str, Any]) -> bool:
    if block.get("geo"):
        return True
    address = block.get("address")
    if isinstance(address, dict) and address.get("addressLocality"):
        return True
    if isinstance(address, str) and "," in address:
        # A best-effort heuristic: a comma-separated string address that
        # looks like "Street, City, State" implies locality info.
        return len([p for p in address.split(",") if p.strip()]) >= 2
    return False


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE * 0.95:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
