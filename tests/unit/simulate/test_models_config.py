"""Tests for models.yaml loader (with dev overlay)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from aeo.simulate.exceptions import VerticalConfigError
from aeo.simulate.models_config import ModelSpec, load_models_config


def test_load_models_config_returns_all_production_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    # Force prod env so the dev overlay does not apply.
    monkeypatch.setenv("AEO_ENV", "prod")
    cfg = load_models_config()
    assert "claude-opus-4-7" in cfg
    spec = cfg["claude-opus-4-7"]
    assert isinstance(spec, ModelSpec)
    assert spec.provider == "anthropic"
    assert spec.api_model_id == "claude-opus-4-7"
    assert spec.cost_input_per_mtok == Decimal("15.00")
    assert spec.cost_output_per_mtok == Decimal("75.00")
    assert spec.grounding == "web_search"


def test_load_models_config_applies_dev_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEO_ENV", "dev")
    cfg = load_models_config()
    assert cfg["claude-opus-4-7"].api_model_id == "claude-haiku-4-5-20251001"
    assert cfg["claude-opus-4-7"].cost_input_per_mtok == Decimal("0.80")


def test_load_models_config_missing_file_raises(tmp_path: Path) -> None:
    bogus = tmp_path / "nope.yaml"
    with pytest.raises(VerticalConfigError) as exc:
        load_models_config(path=bogus)
    assert "nope.yaml" in str(exc.value)


def test_model_spec_rejects_extra_fields() -> None:
    with pytest.raises(ValueError):
        ModelSpec(
            provider="anthropic",
            api_model_id="x",
            cost_input_per_mtok=Decimal("1"),
            cost_output_per_mtok=Decimal("1"),
            grounding="web_search",
            extra_unknown="boom",  # type: ignore[call-arg]
        )
