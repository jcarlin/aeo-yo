"""Tests for filesystem path helpers."""

from __future__ import annotations

from pathlib import Path

from aeo import paths


def test_data_dir_creates(tmp_data_dir: Path) -> None:
    p = paths.data_dir()
    assert p.exists()
    assert p.is_dir()


def test_output_dir_creates(tmp_data_dir: Path) -> None:
    p = paths.output_dir()
    assert p.exists()


def test_run_snapshot_dir_creates(tmp_data_dir: Path) -> None:
    p = paths.run_snapshot_dir("run-abc-123")
    assert p.exists()
    assert p.name == "run-abc-123"


def test_run_crawl_dir_uses_safe_domain(tmp_data_dir: Path) -> None:
    p = paths.run_crawl_dir("run1", "https://acme-plumbing.com/")
    assert "acme-plumbing.com" in p.name
    assert "://" not in str(p)


def test_assets_dir_sanitizes(tmp_data_dir: Path) -> None:
    p = paths.assets_dir("acme/plumbing.com")
    assert "/" not in p.name  # slash sanitized
    assert p.parent.name == "assets"


def test_safe_filename_handles_special_chars() -> None:
    assert paths._safe_filename("a/b c") == "a_b_c"
    assert paths._safe_filename("acme.com:8080") == "acme.com_8080"
    assert paths._safe_filename("plain-name_v1.2") == "plain-name_v1.2"


def test_spend_log_path(tmp_data_dir: Path) -> None:
    p = paths.spend_log()
    assert p.name == "spend.jsonl"
    assert p.parent.exists()
