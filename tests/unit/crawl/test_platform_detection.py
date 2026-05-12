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


def test_detect_platform_raises_on_unregistered() -> None:
    html = (FIXTURES / "unregistered" / "index.html").read_text(encoding="utf-8")
    with pytest.raises(platforms.UnregisteredPlatformError) as exc:
        platforms.detect_platform(html=html)
    assert "ObscureCMS" in str(exc.value) or "unregistered" in str(exc.value).lower()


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
