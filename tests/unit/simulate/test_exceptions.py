"""Exceptions for simulate module."""

from __future__ import annotations

from aeo.simulate.exceptions import (
    BusinessNotFoundError,
    NoUsableLLMClientsError,
    ProviderAuthError,
    VerticalConfigError,
)


def test_no_usable_llm_clients_error_lists_missing_keys() -> None:
    err = NoUsableLLMClientsError(
        configured=["claude-opus-4-7", "gpt-5"],
        missing_env_vars=["ANTHROPIC_API_KEY", "OPENAI_API_KEY"],
    )
    msg = str(err)
    assert "claude-opus-4-7" in msg
    assert "ANTHROPIC_API_KEY" in msg
    assert err.configured == ["claude-opus-4-7", "gpt-5"]
    assert err.missing_env_vars == ["ANTHROPIC_API_KEY", "OPENAI_API_KEY"]


def test_provider_auth_error_carries_status_code() -> None:
    err = ProviderAuthError(provider="anthropic", status_code=401, detail="bad key")
    assert err.status_code == 401
    assert err.provider == "anthropic"
    assert "anthropic" in str(err)
    assert "401" in str(err)


def test_vertical_config_error_carries_path() -> None:
    err = VerticalConfigError(path="config/verticals/missing.yaml", reason="not found")
    assert "missing.yaml" in str(err)
    assert err.path == "config/verticals/missing.yaml"
    assert err.reason == "not found"


def test_business_not_found_error() -> None:
    err = BusinessNotFoundError(domain="example.com")
    assert "example.com" in str(err)
    assert err.domain == "example.com"
