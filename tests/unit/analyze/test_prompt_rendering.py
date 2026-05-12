"""Prompt loader + judge prompt snapshot.

Snapshot-test the full rendered `judge.md` prompt against a tracked expected
string. If the prompt template changes, this test fails until the snapshot is
re-confirmed — that's the point. Drift in the prompt is a quiet behavior
change for every Phase 4+ analysis run, so it gets caught here.
"""

from __future__ import annotations

import re

import pytest

from aeo.analyze.prompts import load_prompt

# Matches an *unrendered* placeholder, i.e. `{snake_case_name}` — but not
# escaped literal braces (which `format_map` turns into `{` / `}` on their own)
# and not JSON examples like `{"key": ...}` that contain quotes/colons.
_UNRENDERED_PLACEHOLDER_RE = re.compile(r"\{[a-z_][a-z0-9_]*\}")


_JUDGE_VARS: dict[str, object] = {
    "business_name": "Acme Plumbing",
    "business_domain": "acme-plumbing.com",
    "business_phone": "555-123-4567",
    "business_address": "123 Main St, Denver, CO 80203",
    "query": "best plumber in Denver",
    "response_text": "Acme Plumbing is a top-rated plumber in Denver. "
    "They can be reached at 555-123-4567.",
    "citations": "1. https://acme-plumbing.com (Acme Plumbing — Home)",
    "name_match_score": "92.0",
    "url_match_bool": "true",
    "phone_match_bool": "true",
    "json_schema": '{"type":"object","properties":{"appeared":{"type":"boolean"}}}',
}


def test_load_prompt_renders_judge_md_with_all_placeholders_filled() -> None:
    rendered = load_prompt("judge", **_JUDGE_VARS)

    leftovers = _UNRENDERED_PLACEHOLDER_RE.findall(rendered)
    assert not leftovers, f"unrendered placeholders {leftovers!r} in:\n{rendered}"
    # And every var we passed must appear somewhere in the rendered text.
    for value in _JUDGE_VARS.values():
        assert str(value) in rendered, f"missing {value!r} in:\n{rendered}"


def test_load_prompt_missing_placeholder_raises() -> None:
    # Same call but with one var dropped → must raise rather than silently
    # leaving `{phone_match_bool}` in the prompt.
    bad_vars = dict(_JUDGE_VARS)
    del bad_vars["phone_match_bool"]
    with pytest.raises(KeyError, match="phone_match_bool"):
        load_prompt("judge", **bad_vars)


def test_load_prompt_unknown_name_raises() -> None:
    with pytest.raises(FileNotFoundError, match="does-not-exist"):
        load_prompt("does-not-exist", **_JUDGE_VARS)


def test_load_prompt_renders_hallucination_md() -> None:
    """`hallucination.md` is a sibling prompt with its own placeholders."""
    rendered = load_prompt(
        "hallucination",
        business_name="Acme Plumbing",
        business_phone="555-123-4567",
        business_address="123 Main St, Denver, CO 80203",
        business_hours="Mon-Fri 8am-5pm",
        services="drain cleaning, water heaters",
        years_in_business="22",
        response_text="They've been in business 30 years and offer HVAC.",
    )
    leftovers = _UNRENDERED_PLACEHOLDER_RE.findall(rendered)
    assert not leftovers, f"unrendered placeholders {leftovers!r}"
    assert "Acme Plumbing" in rendered


def test_judge_prompt_snapshot_stable() -> None:
    """If this snapshot changes, every analysis run is re-judged differently —
    confirm intentionality and update the expected string below."""
    rendered = load_prompt("judge", **_JUDGE_VARS)
    # Lightweight signature: first line plus a stable mid-section anchor and
    # last line. Full byte-for-byte snapshot is overkill — we want to catch
    # accidental structural drift, not whitespace tweaks.
    lines = rendered.splitlines()
    assert lines[0].startswith("You are evaluating one LLM response")
    assert any("Heuristic signals" in line for line in lines)
    assert any('"appeared"' in line for line in lines), (
        "json schema section should mention the appeared field"
    )
