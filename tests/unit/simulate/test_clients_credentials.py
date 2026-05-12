"""Tests for ModelClient ABC and credential validation."""

from __future__ import annotations

from decimal import Decimal

import pytest

from aeo.config import APIKeys
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.simulate import ModelResponse, Query


class _Stub(ModelClient):
    provider = "anthropic"
    env_var = "ANTHROPIC_API_KEY"

    async def query(
        self, query: Query, *, run_id: str
    ) -> ModelResponse:  # pragma: no cover (not exercised)
        raise NotImplementedError


def _spec() -> ModelSpec:
    return ModelSpec(
        provider="anthropic",
        api_model_id="claude-opus-4-7",
        cost_input_per_mtok=Decimal("15"),
        cost_output_per_mtok=Decimal("75"),
        grounding="web_search",
    )


def test_validate_credentials_passes_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    keys = APIKeys()
    _Stub(model_id="claude-opus-4-7", spec=_spec()).validate_credentials(keys)


def test_validate_credentials_raises_with_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # APIKeys reads from .env file when present, so force in-process override.
    keys = APIKeys(anthropic_api_key=None)
    with pytest.raises(ProviderAuthError) as exc:
        _Stub(model_id="claude-opus-4-7", spec=_spec()).validate_credentials(keys)
    assert exc.value.provider == "anthropic"
    assert exc.value.status_code == 401


def test_spec_provider_mismatch_raises() -> None:
    bad_spec = ModelSpec(
        provider="openai",  # _Stub.provider is "anthropic"
        api_model_id="gpt-5",
        cost_input_per_mtok=Decimal("1"),
        cost_output_per_mtok=Decimal("1"),
        grounding="web_search_preview",
    )
    with pytest.raises(ValueError, match="provider"):
        _Stub(model_id="gpt-5", spec=bad_spec)
