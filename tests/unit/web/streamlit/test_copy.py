"""Tests for the Streamlit copy module.

These act as both regression guards (no silent string drift) and
structure guards (templates have the expected shape).
"""

from __future__ import annotations

import re

from aeo.web.streamlit import copy as _copy


def test_sidebar_entries_unique_values() -> None:
    assert len(_copy.SIDEBAR_ENTRIES) == len(set(_copy.SIDEBAR_ENTRIES.values()))


def test_sidebar_entries_have_subtitles() -> None:
    for label in _copy.SIDEBAR_ENTRIES:
        assert label in _copy.SIDEBAR_SUBTITLES, f"missing subtitle for {label!r}"
        assert _copy.SIDEBAR_SUBTITLES[label].strip()


def test_demo_step_labels_count() -> None:
    assert len(_copy.DEMO_STEP_LABELS) == 4
    assert _copy.DEMO_STEP_LABELS == ("Crawl", "Audit", "Simulate", "Analyze")


def test_glossary_terms_non_empty() -> None:
    for key, value in _copy.GLOSSARY.items():
        assert isinstance(value, str)
        assert value.strip(), f"glossary entry {key!r} is empty"
        assert len(value) >= 30, f"glossary entry {key!r} is suspiciously short"


def test_glossary_has_core_jargon() -> None:
    expected_keys = {
        "audit",
        "band",
        "checker",
        "grounding",
        "hallucination",
        "judge",
        "matcher",
        "run_id",
        "score",
        "simulate",
        "vertical",
    }
    missing = expected_keys - _copy.GLOSSARY.keys()
    assert not missing, f"missing glossary keys: {missing}"


def test_errors_have_both_fields() -> None:
    for key, template in _copy.ERRORS.items():
        assert "happened" in template, f"error {key!r} missing 'happened'"
        assert "to_do" in template, f"error {key!r} missing 'to_do'"
        assert template["happened"].strip(), f"error {key!r} 'happened' is empty"
        assert template["to_do"].strip(), f"error {key!r} 'to_do' is empty"


def test_render_error_known_key() -> None:
    rendered = _copy.render_error("url_required")
    assert _copy.ERRORS["url_required"]["happened"] in rendered
    assert _copy.ERRORS["url_required"]["to_do"] in rendered


def test_render_error_unknown_key_does_not_crash() -> None:
    out = _copy.render_error("definitely_not_a_real_key")
    assert "definitely_not_a_real_key" in out


def test_no_placeholder_words_in_copy() -> None:
    """Catch TODO / TBD / FIXME / XXX left in copy strings."""
    pattern = re.compile(r"\bTODO\b|\bTBD\b|\bFIXME\b|\bXXX\b", re.IGNORECASE)
    for name in dir(_copy):
        if name.startswith("_"):
            continue
        value = getattr(_copy, name)
        if isinstance(value, str):
            assert not pattern.search(value), f"placeholder in {name}: {value!r}"
        elif isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, str):
                    assert not pattern.search(v), f"placeholder in {name}[{k!r}]: {v!r}"
                elif isinstance(v, dict):
                    for k2, v2 in v.items():
                        if isinstance(v2, str):
                            assert not pattern.search(v2), (
                                f"placeholder in {name}[{k!r}][{k2!r}]: {v2!r}"
                            )


def test_demo_page_strings_present() -> None:
    assert _copy.DEMO_PAGE_TITLE
    assert _copy.DEMO_PAGE_SUBTITLE
    assert _copy.DEMO_STEP1_SUBTITLE
    assert _copy.DEMO_STEP2_SUBTITLE
    assert _copy.DEMO_STEP3_SUBTITLE


def test_templates_use_named_placeholders() -> None:
    """Templates use {name} placeholders — never positional ones."""
    template_strs = [
        _copy.DEMO_STEP1_DONE_BANNER_TEMPLATE,
        _copy.DEMO_STEP2_CACHED_BADGE_TEMPLATE,
        _copy.DEMO_STEP2_CTA_TEMPLATE,
        _copy.DEMO_STEP2_DONE_BANNER_TEMPLATE,
        _copy.DEMO_STEP2_MISSING_KEYS_TEMPLATE,
        _copy.DEMO_STEP3_CTA_TEMPLATE,
        _copy.DEMO_STEP3_DONE_BANNER_TEMPLATE,
        _copy.DEMO_FOOTER_SESSION_TEMPLATE,
        _copy.DEMO_BUDGET_TEMPLATE,
        _copy.RESUME_BUTTON_TEMPLATE,
    ]
    for tmpl in template_strs:
        assert not re.search(r"\{\d+\}", tmpl), f"positional placeholder in: {tmpl!r}"
        assert re.search(r"\{[A-Za-z_]\w*[^}]*\}", tmpl), f"no named placeholder in: {tmpl!r}"


def test_status_legend_has_all_states() -> None:
    expected = {"○ pending", "◐ running", "● completed", "✗ failed", "↻ resumed"}
    assert set(_copy.STATUS_LEGEND.keys()) == expected


def test_run_history_column_headers_count() -> None:
    """Run-list table has 8 columns — keep header count stable."""
    assert len(_copy.RUN_HISTORY_COLUMN_HEADERS) == 8


def test_run_tab_intros_cover_all_drilldown_tabs() -> None:
    expected_tabs = {"Crawl", "Audit", "Simulate", "Analyze", "Errors / Raw"}
    assert set(_copy.RUN_TAB_INTROS.keys()) == expected_tabs
