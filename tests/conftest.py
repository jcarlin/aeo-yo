"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from sqlalchemy.orm import Session

# Force dev env *before* importing aeo.config so the dev TOML overlay is loaded
# when the dev file exists. Tests that need pristine prod-mode should override.
os.environ.setdefault("AEO_ENV", "dev")
os.environ.setdefault("VCR_RECORD_MODE", "none")

# Pre-configure logging with the file sink disabled so tests don't leak a
# FileHandler against the repo's data/logs directory.
from aeo.observe.logging import configure_logging

configure_logging(write_to_file=False)


@pytest.fixture
def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def tmp_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect data/ and output/ to a tmp path for the duration of one test."""
    data = tmp_path / "data"
    output = tmp_path / "output"
    snapshots = data / "snapshots"
    logs = data / "logs"
    for d in (data, output, snapshots, logs):
        d.mkdir(parents=True, exist_ok=True)

    # Monkey-patch the settings module's paths config
    from aeo import config as cfg

    monkeypatch.setattr(cfg.settings.paths, "data_dir", data)
    monkeypatch.setattr(cfg.settings.paths, "output_dir", output)
    monkeypatch.setattr(cfg.settings.paths, "snapshot_dir", snapshots)
    monkeypatch.setattr(cfg.settings.paths, "log_dir", logs)
    return tmp_path


@pytest.fixture
def in_memory_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    """Provide a fresh in-memory SQLite DB with the schema applied."""
    from aeo.persist import db as db_module
    from aeo.persist.models import Base

    db_module.reset_engine()
    monkeypatch.setattr(
        "aeo.config.settings.database.url",
        "sqlite:///:memory:",
    )
    engine = db_module.get_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with db_module.get_session() as session:
        yield session
    db_module.reset_engine()


# ----- pytest-recording / VCR config -----


@pytest.fixture
def vcr_config() -> dict[str, object]:
    """Shared VCR config for cassette-driven tests under `tests/fixtures/cassettes/simulate/`.

    Records auth headers as `[FILTERED]` so cassettes are safe to commit.
    `record_mode` reads from VCR_RECORD_MODE env (default `none` — replay only).
    """
    return {
        "cassette_library_dir": str(Path(__file__).parent / "fixtures" / "cassettes" / "simulate"),
        "record_mode": os.environ.get("VCR_RECORD_MODE", "none"),
        "filter_headers": [
            "Authorization",
            "x-api-key",
            "x-goog-api-key",
            "x-anthropic-api-key",
        ],
        "match_on": ["method", "scheme", "host", "port", "path", "body"],
    }


# ----- simulate-phase shared fixtures (visible to unit + integration tests) -----


@pytest.fixture
def make_business():
    from aeo.types.business import BusinessProfile, Location

    def _make(
        *,
        domain: str = "example.com",
        name: str = "Acme Plumbing",
        vertical: str = "plumbing",
        city: str = "Denver",
        state: str = "CO",
        neighborhood: str = "Capitol Hill",
    ) -> BusinessProfile:
        return BusinessProfile(
            domain=domain,
            name=name,
            vertical=vertical,
            location=Location(city=city, state=state, neighborhood=neighborhood),
        )

    return _make


@pytest.fixture
def tmp_vertical_yaml(tmp_path: Path):
    def _make(
        *,
        vertical: str = "plumbing",
        templates: dict[str, list[str]] | None = None,
    ) -> Path:
        data = {
            "vertical": vertical,
            "display_name": vertical.title(),
            "schema_org_type": "Plumber",
            "nap_required": True,
            "common_services": ["service A"],
            "query_templates": templates
            or {
                "direct": ["best {vertical} in {city}"],
                "branded": ["{business_name} reviews"],
            },
            "hallucination_check_facts": ["phone_number"],
        }
        path = tmp_path / f"{vertical}.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    return _make


@pytest.fixture
def fake_client():
    """MagicMock-based ModelClient stand-in.

    Default `query()` coroutine writes a snapshot blob so atomicity tests
    have something to find on disk. Tests can override `.query` with an
    `AsyncMock` to assert it is/isn't awaited.
    """
    from aeo.simulate.models_config import ModelSpec
    from aeo.simulate.snapshot import write_response_snapshot
    from aeo.types.simulate import ModelResponse, Query

    spec = ModelSpec(
        provider="anthropic",
        api_model_id="claude-haiku-4-5",
        cost_input_per_mtok=Decimal("0.80"),
        cost_output_per_mtok=Decimal("4.00"),
        grounding="web_search",
    )
    client = MagicMock()
    client.model_id = "claude-haiku-4-5"
    client.provider = "anthropic"
    client.spec = spec

    async def _default_query(q: Query, *, run_id: str) -> ModelResponse:
        snap_path = write_response_snapshot(
            run_id=run_id,
            model_id=client.model_id,
            query_hash=q.hash,
            raw={"ok": True, "query": q.text},
        )
        return ModelResponse(
            model_id=client.model_id,
            provider="anthropic",
            query=q.text,
            query_hash=q.hash,
            response_text="ok",
            citations=[],
            grounded=False,
            input_tokens=100,
            output_tokens=100,
            cost_usd=Decimal("0.001"),
            latency_ms=10,
            raw_response_path=snap_path,
            run_at=datetime.now(UTC),
            raw={"ok": True},
        )

    client.query = _default_query
    return client
