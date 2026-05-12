"""Tests for the client factory (`build_clients`)."""

from __future__ import annotations

import pytest

from aeo.config import APIKeys
from aeo.simulate.exceptions import NoUsableLLMClientsError, ProviderAuthError
from aeo.simulate.models import build_clients
from aeo.simulate.models_config import load_models_config


def _wipe_all_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for v in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PERPLEXITY_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.setenv(v, "")


def test_build_clients_skips_missing_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    _wipe_all_keys(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cfg = load_models_config()
    clients = build_clients(
        cfg,
        requested_ids=["claude-opus-4-7", "gpt-5", "sonar-pro", "gemini-2.5-pro"],
        api_keys=APIKeys(),
        skip_missing=True,
    )
    assert [c.model_id for c in clients] == ["claude-opus-4-7"]


def test_build_clients_raises_when_all_keys_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    _wipe_all_keys(monkeypatch)
    cfg = load_models_config()
    with pytest.raises(NoUsableLLMClientsError) as exc:
        build_clients(
            cfg,
            requested_ids=["claude-opus-4-7", "gpt-5", "sonar-pro", "gemini-2.5-pro"],
            api_keys=APIKeys(),
            skip_missing=True,
        )
    msg = str(exc.value)
    assert "ANTHROPIC_API_KEY" in msg
    assert "OPENAI_API_KEY" in msg


def test_build_clients_skips_unknown_model_id(monkeypatch: pytest.MonkeyPatch) -> None:
    _wipe_all_keys(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cfg = load_models_config()
    clients = build_clients(
        cfg,
        requested_ids=["bogus-model", "claude-opus-4-7"],
        api_keys=APIKeys(),
        skip_missing=True,
    )
    assert [c.model_id for c in clients] == ["claude-opus-4-7"]


def test_build_clients_propagates_when_skip_missing_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _wipe_all_keys(monkeypatch)
    cfg = load_models_config()
    with pytest.raises(ProviderAuthError):
        build_clients(
            cfg,
            requested_ids=["claude-opus-4-7"],
            api_keys=APIKeys(),
            skip_missing=False,
        )
