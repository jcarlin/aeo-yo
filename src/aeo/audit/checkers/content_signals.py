"""content_signals checker (4 pts, iAR-parity).

Parses `Content-Signal:` directives from robots.txt per
https://contentsignals.org/ + the IETF draft. The directive declares AI
usage preferences as a comma-separated list of `key=value` pairs, e.g.
`Content-Signal: ai-train=no, search=yes, ai-input=no`.

Scoring (max 4):
    1pt per recognized signal key (ai-train, search, ai-input) up to 3
    +1pt if every pair parses cleanly as `key=value`
    0 — directive missing entirely → soft-warn (emerging spec)
    0 + error finding — directive present but unparseable
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "content_signals"
POINTS_POSSIBLE = 4.0

_KNOWN_SIGNALS: tuple[str, ...] = ("ai-train", "search", "ai-input")


def check(crawl: CrawlResult) -> CheckResult:
    content = crawl.robots_txt_content
    if not content:
        return _soft_warn_missing(reason="robots.txt is missing")

    directives = [
        line.split(":", 1)[1].strip()
        for line in content.splitlines()
        if line.strip().lower().startswith("content-signal:")
    ]
    if not directives:
        return _soft_warn_missing(reason="No Content-Signal directive in robots.txt")

    declared: set[str] = set()
    malformed: list[str] = []
    for directive in directives:
        for pair in directive.split(","):
            pair = pair.strip()
            if not pair:
                continue
            if "=" not in pair:
                malformed.append(pair)
                continue
            key, _, _value = pair.partition("=")
            declared.add(key.strip().lower())

    if malformed and not declared:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="error",
                    message=f"Content-Signal directive is malformed: {malformed[:3]!r}.",
                    remediation_hint=(
                        "Use the documented `key=value` syntax, e.g. "
                        "`Content-Signal: ai-train=no, search=yes, ai-input=no`."
                    ),
                )
            ],
            raw_evidence={"declared": [], "malformed": malformed},
        )

    matched = declared & set(_KNOWN_SIGNALS)
    points = min(3.0, float(len(matched)))
    if not malformed and declared:
        points += 1.0

    if points >= POINTS_POSSIBLE:
        status = "pass"
        findings: list[Finding] = []
    else:
        status = "warn"
        missing = sorted(set(_KNOWN_SIGNALS) - matched)
        findings = [
            Finding(
                severity="warn",
                message=(
                    f"Content-Signal declares {sorted(matched)}; missing recommended signals {missing}."
                ),
                remediation_hint=(
                    "Append the missing keys, e.g. "
                    "`Content-Signal: ai-train=no, search=yes, ai-input=no`."
                ),
            )
        ]

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=status,
        findings=findings,
        raw_evidence={
            "declared": sorted(declared),
            "matched_known": sorted(matched),
            "malformed": malformed,
        },
    )


def _soft_warn_missing(*, reason: str) -> CheckResult:
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=0.0,
        points_possible=POINTS_POSSIBLE,
        status="warn",
        findings=[
            Finding(
                severity="info",
                message=f"{reason} — no Content-Signal directives to score.",
                remediation_hint=(
                    "Add `Content-Signal: ai-train=no, search=yes, ai-input=no` to robots.txt "
                    "to declare AI usage preferences. See https://contentsignals.org/."
                ),
            )
        ],
        raw_evidence={"declared": [], "malformed": []},
    )
