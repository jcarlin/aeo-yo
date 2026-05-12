"""Alembic upgrade/downgrade round-trip."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def _alembic_cfg(db_path: Path) -> Config:
    repo_root = Path(__file__).resolve().parent.parent.parent
    cfg = Config(str(repo_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(repo_root / "src/aeo/persist/migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


def test_upgrade_creates_all_tables(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    cfg = _alembic_cfg(db)
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db}")
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "businesses",
        "runs",
        "crawls",
        "audits",
        "check_results",
        "simulations",
        "analyses",
        "competitor_mentions",
        "hallucinations",
        "assets",
        "reports",
        "alembic_version",
    }
    assert expected.issubset(tables)


def test_round_trip(tmp_path: Path) -> None:
    db = tmp_path / "rt.db"
    cfg = _alembic_cfg(db)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db}")
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert "businesses" in tables
    assert "simulations" in tables


def test_longitudinal_index_present(tmp_path: Path) -> None:
    db = tmp_path / "idx.db"
    cfg = _alembic_cfg(db)
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db}")
    inspector = inspect(engine)
    indexes = {idx["name"] for idx in inspector.get_indexes("simulations")}
    assert "ix_simulations_longitudinal" in indexes
