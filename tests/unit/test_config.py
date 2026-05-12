"""Tests for config loading and dev overlay."""

from __future__ import annotations

from pathlib import Path

import pytest

from aeo.config import APIKeys, Settings, load_settings


def test_settings_loads_from_default_toml() -> None:
    settings = load_settings()
    assert isinstance(settings, Settings)
    assert settings.paths.data_dir == Path("./data")
    assert settings.database.url.startswith("sqlite")
    assert settings.crawl.max_depth == 3
    assert settings.crawl.user_agent.startswith("AEO-Auditor")
    assert "claude-opus-4-7" in settings.simulate.default_models


def test_settings_extra_forbid() -> None:
    """Unknown keys in TOML cause validation errors — prevents config drift."""
    with pytest.raises(ValueError):
        Settings.model_validate({"unknown_section": {"x": 1}})


def test_dev_overlay_applies(tmp_path: Path) -> None:
    base = tmp_path / "settings.toml"
    base.write_text(
        "[budgets]\nper_run_hard_cap_usd = 25.0\nper_batch_hard_cap_usd = 500.0\ndaily_hard_cap_usd = 100.0\n"
    )
    dev = tmp_path / "settings.dev.toml"
    dev.write_text("[budgets]\nper_run_hard_cap_usd = 1.0\n")

    settings = load_settings(toml_paths=[base, dev])
    assert settings.budgets.per_run_hard_cap_usd == 1.0
    assert settings.budgets.daily_hard_cap_usd == 100.0  # untouched by overlay


def test_missing_toml_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings(toml_paths=[tmp_path / "nonexistent.toml"])


def test_api_keys_optional() -> None:
    """API keys may all be absent — handled per simulate.skip_missing_keys."""
    keys = APIKeys.model_construct()  # bypass env loading
    assert isinstance(keys.available_providers(), set)


def test_api_keys_reports_available_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("PERPLEXITY_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "g-test")
    keys = APIKeys()
    providers = keys.available_providers()
    assert "anthropic" in providers
    assert "openai" in providers
    assert "google" in providers
    assert "perplexity" not in providers  # empty string excluded
