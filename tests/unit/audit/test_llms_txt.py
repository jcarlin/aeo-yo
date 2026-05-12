"""Audit checker: llms.txt (15 pts).

Per llmstxt.org spec, a conforming file has:
    - An H1 title (`# <Site Name>`)
    - Optional blockquote summary (`> ...`)
    - Optional priority section ("Optional" H2 is the well-known last section)
    - Sections (H2 headings) listing markdown links with descriptions
    - Optional token-count annotations (e.g., `[Title](url): 320 tokens`)

Scoring (sums to 15):
    5 — file exists
    4 — has an H1 title at the top
    3 — has at least one entry (markdown link `[text](url)`)
    3 — has at least one H2 section AND at least one entry carries a token count
"""

from __future__ import annotations

from aeo.audit.checkers import llms_txt

from .conftest import make_crawl


def test_missing_llms_txt_fails() -> None:
    result = llms_txt.check(make_crawl(llms_txt_content=None))
    assert result.checker_id == "llms_txt"
    assert result.points_possible == 15.0
    assert result.points_earned == 0.0
    assert result.status == "fail"
    assert any("missing" in f.message.lower() for f in result.findings)


def test_empty_llms_txt_only_file_exists_points() -> None:
    result = llms_txt.check(make_crawl(llms_txt_content="\n\n"))
    # File exists (5) but no H1, no entries, no section structure.
    assert result.points_earned == 5.0
    assert result.status == "fail"


def test_llms_txt_with_only_title() -> None:
    result = llms_txt.check(make_crawl(llms_txt_content="# Acme Plumbing\n"))
    # exists(5) + H1(4) = 9
    assert result.points_earned == 9.0
    assert result.status == "warn"


def test_llms_txt_with_title_and_entries_but_no_sections() -> None:
    content = """# Acme Plumbing

[Services](https://example.com/services)
[Contact](https://example.com/contact)
"""
    result = llms_txt.check(make_crawl(llms_txt_content=content))
    # exists(5) + H1(4) + entries(3) = 12
    assert result.points_earned == 12.0


def test_perfect_llms_txt_full_score() -> None:
    content = """# Acme Plumbing

> Family-owned plumber in Denver, CO since 1998.

## Services

- [Drain cleaning](https://example.com/services/drain): 320 tokens
- [Water heater install](https://example.com/services/heater): 410 tokens

## Optional

- [Blog](https://example.com/blog)
"""
    result = llms_txt.check(make_crawl(llms_txt_content=content))
    assert result.points_earned == 15.0
    assert result.status == "pass"


def test_llms_txt_section_without_token_counts_partial() -> None:
    content = """# Acme

## Services

- [Services](https://example.com/services)
- [Contact](https://example.com/contact)
"""
    result = llms_txt.check(make_crawl(llms_txt_content=content))
    # exists(5) + H1(4) + entries(3) + H2 only (no token counts) = 12
    assert result.points_earned == 12.0


def test_llms_txt_token_counts_without_h2_partial() -> None:
    """Token counts present but no H2 section: covers the no-h2 / has-tokens branch."""
    content = """# Acme

- [Services](https://example.com/services): 320 tokens
- [Contact](https://example.com/contact): 110 tokens
"""
    result = llms_txt.check(make_crawl(llms_txt_content=content))
    # exists(5) + H1(4) + entries(3) + no H2 -> miss(0) = 12; only no-h2 finding
    assert result.points_earned == 12.0
    assert any("h2" in f.message.lower() for f in result.findings)
    assert not any("token" in f.message.lower() for f in result.findings)


def test_constants_match_checker_module() -> None:
    assert llms_txt.CHECKER_ID == "llms_txt"
    assert llms_txt.POINTS_POSSIBLE == 15.0
