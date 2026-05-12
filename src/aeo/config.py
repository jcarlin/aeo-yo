"""Configuration loading and validation.

Loads `config/settings.toml` (always) and overlays `config/settings.dev.toml`
when `AEO_ENV=dev`. API keys are loaded from `.env` via pydantic-settings.

Pattern: two singletons exposed at module level — `settings` for typed config,
`api_keys` for secrets. Tests reload via `load_settings(toml_paths=...)`.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# ----------------- Typed config models -----------------


class PathsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data_dir: Path = Path("./data")
    output_dir: Path = Path("./output")
    snapshot_dir: Path = Path("./data/snapshots")
    log_dir: Path = Path("./data/logs")


class DatabaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = "sqlite:///data/aeo.db"
    checkpoint_url: str = "sqlite:///data/aeo_checkpoints.db"


class CrawlConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_depth: int = 3
    max_pages: int = 500
    concurrency: int = 5
    politeness_delay_ms: int = 1000
    respect_robots: bool = True
    enable_js_render: bool = True
    capture_screenshots: bool = False
    user_agent: str = "AEO-Auditor/1.0 (+https://aeo.example/auditor)"


class SimulateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_models: list[str] = Field(default_factory=list)
    concurrency: int = 5
    max_retries: int = 3
    default_query_count: int = 50
    skip_missing_keys: bool = True


class AnalyzeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    judge_model: str = "claude-sonnet-4-6"
    judge_concurrency: int = 10
    judge_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)


class BudgetsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    per_run_hard_cap_usd: float = 25.0
    per_batch_hard_cap_usd: float = 500.0
    daily_hard_cap_usd: float = 100.0


class ReportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agency_name: str = "TBD"
    agency_logo_path: Path = Path("./src/aeo/report/assets/logo.svg")
    primary_color: str = "#0A2540"
    accent_color: str = "#00D4AA"
    contact_email: str = "hello@aeo.example"


class I18nConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_locale: str = "en-US"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    env: Literal["prod", "dev"] = "prod"
    paths: PathsConfig = Field(default_factory=PathsConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    crawl: CrawlConfig = Field(default_factory=CrawlConfig)
    simulate: SimulateConfig = Field(default_factory=SimulateConfig)
    analyze: AnalyzeConfig = Field(default_factory=AnalyzeConfig)
    budgets: BudgetsConfig = Field(default_factory=BudgetsConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)
    i18n: I18nConfig = Field(default_factory=I18nConfig)


# ----------------- TOML loading -----------------


def _deep_merge(base: dict[str, object], overlay: dict[str, object]) -> dict[str, object]:
    """Recursively merge `overlay` on top of `base`. Returns a new dict."""
    result: dict[str, object] = dict(base)
    for key, value in overlay.items():
        existing = result.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            result[key] = _deep_merge(existing, value)
        else:
            result[key] = value
    return result


def _resolve_toml_paths(env: str) -> list[Path]:
    base = _REPO_ROOT / "config" / "settings.toml"
    paths = [base]
    if env == "dev":
        dev = _REPO_ROOT / "config" / "settings.dev.toml"
        if dev.exists():
            paths.append(dev)
    return paths


def load_settings(toml_paths: list[Path] | None = None) -> Settings:
    """Load settings from TOML, with dev overlay if AEO_ENV=dev. Tests pass explicit paths."""
    env = os.environ.get("AEO_ENV", "prod").lower()
    if env not in ("prod", "dev"):
        env = "prod"

    paths = toml_paths if toml_paths is not None else _resolve_toml_paths(env)
    merged: dict[str, object] = {"env": env}
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"Settings TOML not found: {path}")
        data = tomllib.loads(path.read_text())
        merged = _deep_merge(merged, data)
    return Settings.model_validate(merged)


# ----------------- API keys (env-only) -----------------


class APIKeys(BaseSettings):
    """API keys loaded from environment (or .env file). Optional fields — missing keys are handled per `simulate.skip_missing_keys`."""

    model_config = SettingsConfigDict(
        env_file=str(_REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    perplexity_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None

    def available_providers(self) -> set[str]:
        """Return set of provider IDs whose keys are present and non-empty."""
        providers: set[str] = set()
        if self.anthropic_api_key and self.anthropic_api_key.get_secret_value():
            providers.add("anthropic")
        if self.openai_api_key and self.openai_api_key.get_secret_value():
            providers.add("openai")
        if self.perplexity_api_key and self.perplexity_api_key.get_secret_value():
            providers.add("perplexity")
        if self.google_api_key and self.google_api_key.get_secret_value():
            providers.add("google")
        return providers


# ----------------- Module-level singletons -----------------

settings: Settings = load_settings()
api_keys: APIKeys = APIKeys()
