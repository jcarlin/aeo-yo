"""Audit runner orchestrates the 15 registered checkers and produces an AuditResult.

A perfect input → exactly 100 points and band "Strong".
A worst-case input (no auxiliary files, no JSON-LD, JS-only) sits in Critical.
"""

from __future__ import annotations

import math

from aeo.audit import runner
from aeo.audit.checkers import (
    agent_permissions,
    agents_md,
    llms_txt,
    nap_consistency,
    robots_txt,
    schema_org,
    semantic,
    sitemap,
    ssr,
    token_budget,
)
from aeo.types.business import BusinessFacts
from aeo.types.crawl import Heading

from .conftest import make_crawl, make_page

_PERFECT_ROBOTS = """User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: OAI-SearchBot
Allow: /

Sitemap: https://example.com/sitemap.xml
"""

_PERFECT_LLMS = """# Acme Plumbing

> Family-owned plumber in Denver.

## Services

- [Drain cleaning](https://example.com/services/drain): 320 tokens

## Optional

- [Blog](https://example.com/blog)
"""

_PERFECT_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://example.com/</loc></url>
</urlset>
"""

_PERFECT_AGENTS = (
    "# AGENTS.md\n\n## Business\nAcme Plumbing — Denver plumber since 1998.\n"
    "## Services\nDrain cleaning, water heater install, sewer line repair.\n"
    "## Hours\nMon-Fri 7am-7pm.\n## NAP\nName: Acme Plumbing\nPhone: 303-555-0142\n"
    "Address: 1820 Welton St, Denver, CO\n"
)

_PERFECT_AGENT_PERMS = '{"version":"0.1","policies":[{"agent":"GPTBot","allow":["/"]}]}'

_PERFECT_SCHEMA = {
    "@type": "Plumber",
    "name": "Acme Plumbing",
    "telephone": "+1-303-555-0142",
    "address": {
        "streetAddress": "1820 Welton St",
        "addressLocality": "Denver",
        "addressRegion": "CO",
    },
    "openingHours": "Mo-Fr 07:00-19:00",
    "geo": {"latitude": 39.7, "longitude": -105.0},
}


def _perfect_page() -> object:
    return make_page(
        url="https://example.com/",
        headings=[
            Heading(level=1, text="Acme"),
            Heading(level=2, text="Services"),
            Heading(level=3, text="Drain"),
        ],
        json_ld=[_PERFECT_SCHEMA],
        markdown="Acme Plumbing — Denver plumber since 1998. " * 5,
        token_count=1200,
    )


def _perfect_crawl():
    page = _perfect_page()
    return make_crawl(
        pages=[page],
        no_js_pages={page.url: page},
        business_facts=BusinessFacts(phone="(303) 555-0142", address="1820 Welton St, Denver, CO"),
        robots_txt_content=_PERFECT_ROBOTS,
        llms_txt_content=_PERFECT_LLMS,
        agents_md_content=_PERFECT_AGENTS,
        sitemap_xml_content=_PERFECT_SITEMAP,
        agent_permissions_content=_PERFECT_AGENT_PERMS,
    )


def test_perfect_crawl_scores_one_hundred() -> None:
    audit = runner.run_audit(_perfect_crawl(), run_id="test")
    # 100/119 (the 5 iAR-parity additions soft-warn at 0 since the fixture
    # doesn't populate their new aux fields). 100/119 = 84% > 80% → Strong.
    assert math.isclose(audit.score_total, 100.0)
    assert audit.band == "Strong"
    # All 15 registered checkers ran and emitted CheckResults.
    assert len(audit.check_results) == 15
    assert {cr.checker_id for cr in audit.check_results} == {
        robots_txt.CHECKER_ID,
        llms_txt.CHECKER_ID,
        agents_md.CHECKER_ID,
        ssr.CHECKER_ID,
        semantic.CHECKER_ID,
        token_budget.CHECKER_ID,
        schema_org.CHECKER_ID,
        sitemap.CHECKER_ID,
        nap_consistency.CHECKER_ID,
        agent_permissions.CHECKER_ID,
        # iAR-parity additions (docs/IAR-PARITY-HYBRID-PLAN.md Part A).
        "markdown_negotiation",
        "content_signals",
        "web_bot_auth",
        "mcp_server_card",
        "agent_skills_index",
    }
    assert audit.score_max == 119.0


def test_worst_case_lands_in_critical_band() -> None:
    # JS-only site: rendered has content, no_js empty. No aux files.
    rendered = make_page(url="https://example.com/", markdown="A" * 1000, token_count=20000)
    no_js = make_page(url="https://example.com/", markdown="", rendered=False)
    crawl = make_crawl(
        pages=[rendered],
        no_js_pages={"https://example.com/": no_js},
        robots_txt_content=None,
        llms_txt_content=None,
        agents_md_content=None,
        sitemap_xml_content=None,
        agent_permissions_content=None,
    )
    audit = runner.run_audit(crawl, run_id="test")
    assert audit.score_total <= 30.0
    assert audit.band == "Critical"


def test_run_audit_is_deterministic_for_same_input() -> None:
    """Re-running on the same CrawlResult produces an identical score."""
    crawl = _perfect_crawl()
    first = runner.run_audit(crawl, run_id="test")
    second = runner.run_audit(crawl, run_id="test")
    assert math.isclose(first.score_total, second.score_total)
    assert first.band == second.band
    assert [c.checker_id for c in first.check_results] == [
        c.checker_id for c in second.check_results
    ]


def test_checker_points_sum_to_registry_total() -> None:
    """10 PRD §8.2 checkers (100 pts) + 5 iAR-parity additions (19 pts) = 119."""
    total_possible = sum(c.POINTS_POSSIBLE for c in runner.CHECKERS)
    assert math.isclose(total_possible, 119.0)
