"""Loader for config/models.yaml + config/models.dev.yaml overlay.

`AEO_ENV=dev` swaps production models for cheap variants without changing
any caller code. Used by the runner for cost projection and by clients
for the actual API model_id to send.
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict

from aeo.simulate.exceptions import VerticalConfigError

Provider = Literal["anthropic", "openai", "perplexity", "google"]
GroundingMode = Literal["web_search", "web_search_preview", "google_search", "native"]


class ModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Provider
    api_model_id: str
    cost_input_per_mtok: Decimal
    cost_output_per_mtok: Decimal
    grounding: GroundingMode


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise VerticalConfigError(path=str(path), reason="file not found")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "models" not in data:
        raise VerticalConfigError(path=str(path), reason="missing top-level `models` key")
    models = data["models"]
    if not isinstance(models, dict):
        raise VerticalConfigError(path=str(path), reason="`models` must be a mapping")
    return models


def load_models_config(path: Path | None = None) -> dict[str, ModelSpec]:
    """Load production models; overlay dev variants when AEO_ENV=dev and no explicit path."""
    base_path = path or (_project_root() / "config" / "models.yaml")
    base = _read_yaml(base_path)

    env = os.environ.get("AEO_ENV", "prod").lower()
    if env == "dev" and path is None:
        dev_path = _project_root() / "config" / "models.dev.yaml"
        if dev_path.exists():
            overlay = _read_yaml(dev_path)
            base = {**base, **overlay}

    return {model_id: ModelSpec(**fields) for model_id, fields in base.items()}
