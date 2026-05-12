"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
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

    monkeypatch.setattr(cfg.settings.paths, "data_dir", str(data))
    monkeypatch.setattr(cfg.settings.paths, "output_dir", str(output))
    monkeypatch.setattr(cfg.settings.paths, "snapshot_dir", str(snapshots))
    monkeypatch.setattr(cfg.settings.paths, "log_dir", str(logs))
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
