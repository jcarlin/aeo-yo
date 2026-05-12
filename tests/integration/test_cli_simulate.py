"""CLI tests for `aeo simulate`."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from aeo.cli import app
from aeo.persist.models import BusinessRow


def _wipe_keys_except(monkeypatch: pytest.MonkeyPatch, *kept: str) -> None:
    for v in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PERPLEXITY_API_KEY", "GOOGLE_API_KEY"):
        if v in kept:
            monkeypatch.setenv(v, "sk-test")
        else:
            monkeypatch.setenv(v, "")


def test_cli_simulate_help_lists_url_and_domain_flags() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["simulate", "--help"])
    assert result.exit_code == 0
    for flag in ("--url", "--domain", "--vertical", "--city", "--dry-run", "--yes", "--force"):
        assert flag in result.stdout


def test_cli_simulate_requires_url_xor_domain() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["simulate", "--vertical", "plumbing"])
    assert result.exit_code == 2
    assert "exactly one" in result.stdout.lower()


def test_cli_simulate_rejects_both_url_and_domain() -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "simulate",
            "--url",
            "https://x.example/",
            "--domain",
            "x.example",
            "--vertical",
            "plumbing",
        ],
    )
    assert result.exit_code == 2


def test_cli_simulate_unknown_domain(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "simulate",
            "--domain",
            "nobody-here.example",
            "--vertical",
            "plumbing",
            "--city",
            "Denver",
        ],
    )
    assert result.exit_code == 2
    assert "not found" in result.stdout.lower()


def test_cli_simulate_no_usable_models(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch)
    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.commit()

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "simulate",
            "--domain",
            "x.example",
            "--vertical",
            "plumbing",
            "--city",
            "Denver",
        ],
    )
    assert result.exit_code == 2
    assert "no usable" in result.stdout.lower()


def test_cli_simulate_dry_run_cached_domain(
    in_memory_db, tmp_data_dir, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wipe_keys_except(monkeypatch, "ANTHROPIC_API_KEY")
    biz = BusinessRow(domain="acme.example", name="Acme", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.commit()

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "simulate",
            "--domain",
            "acme.example",
            "--vertical",
            "plumbing",
            "--city",
            "Denver",
            "--dry-run",
            "--yes",
        ],
    )
    assert result.exit_code == 0
    assert "dry-run" in result.stdout.lower()
    assert "projected_cost" in result.stdout.lower()
