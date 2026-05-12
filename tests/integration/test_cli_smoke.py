"""Smoke tests for the CLI shell — verifies --help and --version work."""

from __future__ import annotations

from typer.testing import CliRunner

from aeo.cli import app


def test_cli_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "aeo" in result.stdout.lower() or "AEO" in result.stdout
    # All Phase-N subcommands declared
    for cmd in ("scan", "crawl", "audit", "simulate", "analyze", "remediate", "report", "batch"):
        assert cmd in result.stdout


def test_cli_version() -> None:
    from aeo import __version__

    runner = CliRunner()
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_cli_subcommand_exits_with_phase_message() -> None:
    """Subcommands declared before their owning phase exit cleanly with code 2.

    `crawl` (Phase 1), `audit` (Phase 2), `simulate` (Phase 3), and `analyze`
    (Phase 4) are wired. `remediate` is the earliest remaining stub (Phase 6).
    """
    runner = CliRunner()
    result = runner.invoke(app, ["remediate", "--domain", "example.com"])
    assert result.exit_code == 2
    assert "phase" in result.stdout.lower()


def test_cli_audit_help_lists_phase2_options() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["audit", "--help"])
    assert result.exit_code == 0
    for flag in ("--url", "--vertical", "--city"):
        assert flag in result.stdout


def test_cli_crawl_help_lists_phase1_options() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["crawl", "--help"])
    assert result.exit_code == 0
    for flag in ("--url", "--vertical", "--city", "--max-depth", "--max-pages"):
        assert flag in result.stdout


def test_cli_resume_help_lists_run_id() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["resume", "--help"])
    assert result.exit_code == 0
    assert "--run-id" in result.stdout


def test_cli_show_subgroup_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["show", "--help"])
    assert result.exit_code == 0
    assert "business" in result.stdout
    assert "run" in result.stdout
    assert "simulations" in result.stdout


def test_cli_intel_subgroup_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["intel", "--help"])
    assert result.exit_code == 0
    assert "leaderboard" in result.stdout
    assert "competitors" in result.stdout


def test_cli_bank_subgroup_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["bank", "--help"])
    assert result.exit_code == 0
    assert "list" in result.stdout
    assert "validate" in result.stdout
    assert "suggest" in result.stdout
