"""Smoke test: vcr_config fixture is wired and filters auth headers."""

from __future__ import annotations


def test_vcr_config_filters_auth_headers(vcr_config) -> None:
    assert "Authorization" in vcr_config["filter_headers"]
    assert "x-api-key" in vcr_config["filter_headers"]
    assert "x-goog-api-key" in vcr_config["filter_headers"]
    assert "x-anthropic-api-key" in vcr_config["filter_headers"]


def test_vcr_config_default_record_mode_is_none(vcr_config) -> None:
    # Top-level conftest sets VCR_RECORD_MODE=none by default, so cassette-driven
    # tests fail loudly if a cassette is missing rather than silently recording.
    assert vcr_config["record_mode"] == "none"


def test_vcr_config_cassette_library_dir_points_to_simulate(vcr_config) -> None:
    library = str(vcr_config["cassette_library_dir"])
    assert library.endswith("fixtures/cassettes/simulate")
