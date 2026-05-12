"""Tests for the API-key sidebar helpers used by the UI."""

from __future__ import annotations

import os

import pytest

from aeo.web.streamlit.keys import (
    PROVIDER_ENV_VARS,
    ProviderKeyStatus,
    list_provider_status,
    set_provider_key,
)


@pytest.fixture(autouse=True)
def _scrub_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in PROVIDER_ENV_VARS.values():
        monkeypatch.delenv(var, raising=False)


def test_provider_env_vars_includes_all_four_providers() -> None:
    assert set(PROVIDER_ENV_VARS) == {"anthropic", "openai", "perplexity", "google"}


def test_list_status_returns_missing_when_no_env() -> None:
    statuses = list_provider_status()
    assert all(s.is_set is False for s in statuses)
    assert {s.provider for s in statuses} == {"anthropic", "openai", "perplexity", "google"}


def test_list_status_marks_set_when_env_present(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")
    by_name = {s.provider: s for s in list_provider_status()}
    assert by_name["anthropic"].is_set is True
    assert by_name["openai"].is_set is False


def test_list_status_treats_empty_string_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    by_name = {s.provider: s for s in list_provider_status()}
    assert by_name["openai"].is_set is False


def test_set_provider_key_writes_env() -> None:
    set_provider_key("anthropic", "sk-new-key")
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-new-key"


def test_set_provider_key_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="unknown provider"):
        set_provider_key("not-a-provider", "x")


def test_set_provider_key_strips_whitespace() -> None:
    set_provider_key("openai", "  sk-trim-me  ")
    assert os.environ["OPENAI_API_KEY"] == "sk-trim-me"


def test_set_provider_key_empty_clears_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-old")
    set_provider_key("anthropic", "")
    assert "ANTHROPIC_API_KEY" not in os.environ


def test_provider_key_status_is_pydantic_with_extra_forbid() -> None:
    with pytest.raises(Exception):  # noqa: B017
        ProviderKeyStatus(provider="anthropic", is_set=True, surprise="x")  # type: ignore[call-arg]


def test_apikeys_picks_up_runtime_setenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Setting via set_provider_key must be visible to a fresh APIKeys() instance."""
    from aeo.config import APIKeys

    set_provider_key("anthropic", "sk-rt-1")
    keys = APIKeys()
    assert keys.anthropic_api_key is not None
    assert keys.anthropic_api_key.get_secret_value() == "sk-rt-1"
