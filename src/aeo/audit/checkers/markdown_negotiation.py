"""markdown_negotiation checker (4 pts, iAR-parity).

Probes whether the site honors `Accept: text/markdown` content negotiation —
an emerging convention that lets agents request a clean markdown view of an
HTML page. Cloudflare's iAR scores this under the Content category.

Scoring:
    4 — response Content-Type is text/markdown (negotiation honored)
    2 — response is HTML but advertises `Vary: Accept` (server is aware, didn't honor)
    0 — response is HTML with no Vary: Accept header (no negotiation at all)
    0 — probe failed during crawl (network error / no response) → soft-warn

The probe itself runs in `crawl_site` (`_probe_markdown_negotiation`) so the
checker stays sync over a pre-fetched `MarkdownProbe`.
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "markdown_negotiation"
POINTS_POSSIBLE = 4.0


def check(crawl: CrawlResult) -> CheckResult:
    probe = crawl.markdown_negotiation
    if probe is None:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="info",
                    message="Markdown-negotiation probe did not return — site unreachable or fetcher refused.",
                    remediation_hint=(
                        "Re-run the audit when the site is reachable; this is informational only."
                    ),
                )
            ],
            raw_evidence={"probe_ran": False},
        )

    if probe.content_type.lower().startswith("text/markdown"):
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=POINTS_POSSIBLE,
            points_possible=POINTS_POSSIBLE,
            status="pass",
            findings=[],
            raw_evidence={
                "probe_ran": True,
                "content_type": probe.content_type,
                "vary_accept": probe.vary_accept,
            },
        )

    if probe.vary_accept:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=2.0,
            points_possible=POINTS_POSSIBLE,
            status="warn",
            findings=[
                Finding(
                    severity="warn",
                    message=(
                        "Server returned HTML but advertised `Vary: Accept` — markdown negotiation "
                        "is recognized but not honored."
                    ),
                    remediation_hint=(
                        "Configure the server to return Content-Type: text/markdown when the "
                        "request's Accept header includes text/markdown. See "
                        "https://developers.cloudflare.com/agents/markdown-for-agents/."
                    ),
                )
            ],
            raw_evidence={"probe_ran": True, "content_type": probe.content_type, "vary_accept": True},
        )

    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=0.0,
        points_possible=POINTS_POSSIBLE,
        status="warn",
        findings=[
            Finding(
                severity="warn",
                message="Site does not support markdown content negotiation (Accept: text/markdown → text/html).",
                remediation_hint=(
                    "Return Content-Type: text/markdown when agents request it via Accept. See "
                    "Cloudflare's Markdown-for-Agents docs."
                ),
            )
        ],
        raw_evidence={
            "probe_ran": True,
            "content_type": probe.content_type,
            "vary_accept": False,
        },
    )
