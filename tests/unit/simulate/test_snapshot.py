"""Tests for snapshot writer atomicity."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aeo.simulate.snapshot import write_response_snapshot


def test_write_response_snapshot_returns_expected_path(tmp_data_dir: Path) -> None:
    p = write_response_snapshot(
        run_id="r1", model_id="claude-opus-4-7", query_hash="abc123", raw={"hello": "world"}
    )
    assert p.exists()
    assert p.parent.name == "claude-opus-4-7"
    assert p.name == "abc123.json"
    assert json.loads(p.read_text()) == {"hello": "world"}


def test_write_response_snapshot_overwrites_idempotently(tmp_data_dir: Path) -> None:
    p1 = write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 1})
    p2 = write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 2})
    assert p1 == p2
    assert json.loads(p2.read_text()) == {"v": 2}


def test_write_response_snapshot_uses_tmp_then_rename(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Atomic order: tmp file written, then renamed. Verifies tmp suffix and single replace."""
    real_replace = Path.replace
    rename_calls: list[tuple[Path, Path]] = []

    def fake_replace(self: Path, target: Path) -> Path:
        rename_calls.append((Path(self), Path(target)))
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", fake_replace)
    write_response_snapshot(run_id="r1", model_id="m", query_hash="h", raw={"v": 1})
    assert len(rename_calls) == 1
    src, _dst = rename_calls[0]
    assert src.suffix == ".tmp"
