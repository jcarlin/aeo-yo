"""Platform-detection registry (`aeo.crawl.platforms`).

Per Open Decision #5: detection MUST refuse with a clear error when no
profile matches — better to say "we don't support this yet" than ship
garbage findings downstream.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aeo.crawl import platforms

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sites"


@pytest.mark.parametrize(
    ("fixture_dir", "expected_platform"),
    [
        ("wordpress", "wordpress"),
        ("wix", "wix"),
        ("squarespace", "squarespace"),
        ("webflow", "webflow"),
        ("duda", "duda"),
        ("react_spa", "react_spa"),
        ("raw_html", "raw_html"),
        # WordPress-on-wpcloud fixture: rendered HTML has had wp-content/
        # wp-json/wp-includes scrubbed by Otto/MetaSync, and the generator
        # meta is not "WordPress". No known signature matches → must fall
        # back to raw_html rather than refuse the page.
        ("wordpress_wpcloud", "raw_html"),
        # Synthetic "we don't know what this CMS is" fixture — same expectation.
        ("unregistered", "raw_html"),
    ],
)
def test_detect_platform_classifies_each_fixture(fixture_dir: str, expected_platform: str) -> None:
    html = (FIXTURES / fixture_dir / "index.html").read_text(encoding="utf-8")
    assert platforms.detect_platform(html=html) == expected_platform


def test_detect_platform_uses_response_headers_when_provided() -> None:
    """Squarespace serves a `Server: Squarespace` header; that alone should classify."""
    minimal_html = "<!DOCTYPE html><html><body>Hi</body></html>"
    headers = {"Server": "Squarespace"}
    assert platforms.detect_platform(html=minimal_html, headers=headers) == "squarespace"


def test_detect_platform_classifies_wpcloud_wordpress_via_server_header() -> None:
    """WordPress.com Atomic / wpcloud-hosted sites should classify as wordpress via Server header."""
    minimal_html = "<!DOCTYPE html><html><head><title>Hi</title></head><body>Hi</body></html>"
    headers = {"Server": "WordPress.com (wpcloud)"}
    assert platforms.detect_platform(html=minimal_html, headers=headers) == "wordpress"


def test_detect_platform_falls_back_to_raw_html_when_unregistered() -> None:
    """Unknown CMS + unknown generator → raw_html, not a raised exception.

    Open Decision #5 (refuse-on-unknown) was reversed in May 2026: nothing
    downstream branches on platform_id, and `raw_html` selectors + the
    regex fallbacks in ground_truth.extract_business_facts are good enough
    for a generic site. See docs/PLATFORM-DETECTION-FALLBACK-PLAN.md.
    """
    html = (FIXTURES / "unregistered" / "index.html").read_text(encoding="utf-8")
    assert platforms.detect_platform(html=html) == "raw_html"


def test_load_profiles_returns_registered_keys() -> None:
    profiles = platforms.load_profiles()
    expected_keys = {"wordpress", "wix", "squarespace", "webflow", "duda", "raw_html", "react_spa"}
    assert expected_keys.issubset(set(profiles.keys()))


def test_profile_exposes_ground_truth_selectors_and_wait_for() -> None:
    profile = platforms.load_profiles()["wix"]
    assert profile.platform_id == "wix"
    # wix needs JS to render, so a wait selector matters.
    assert profile.wait_for is not None
    assert profile.ground_truth_selectors.phone_selectors  # non-empty


def test_raw_html_profile_does_not_require_js_render() -> None:
    profile = platforms.load_profiles()["raw_html"]
    assert profile.requires_js is False


def test_react_spa_profile_requires_js_render() -> None:
    profile = platforms.load_profiles()["react_spa"]
    assert profile.requires_js is True
