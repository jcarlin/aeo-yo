"""CLI smoke for `aeo analyze --run-id X`.

The handler must delegate to `driver.run_analyze` and pipe the result through
`render_analysis_results`. No business logic in cli.py itself (§15.1).
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from typer.testing import CliRunner

from aeo.cli import app
from aeo.types.analyze import (
    AnalyzeResult,
    CompetitorMention,
    Hallucination,
    QueryAnalysis,
)


def _qa(*, appeared: bool = True, competitors: list[str] | None = None) -> QueryAnalysis:
    return QueryAnalysis(
        appeared=appeared,
        appearance_confidence=0.9 if appeared else 0.05,
        rank=1 if appeared else None,
        citation_type="named_in_prose" if appeared else "none",
        context_snippet="",
        context_accuracy="not_applicable",
        sentiment="positive" if appeared else "none",
        competitors_mentioned=[
            CompetitorMention(name=n, url=None, rank=None, context_snippet="")
            for n in (competitors or [])
        ],
        hallucinations=[
            Hallucination(
                claim_type="phone",
                llm_claim="555-9999",
                ground_truth="555-1234",
                severity="high",
            )
        ]
        if appeared
        else [],
        judge_reasoning="",
        judge_model="claude-sonnet-4-6",
        judge_cost_usd=Decimal("0.001"),
    )


@pytest.fixture
def patched_driver(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Replace `driver.run_analyze` with an AsyncMock returning a known result."""
    result = AnalyzeResult(
        run_id="r1",
        analyses=[
            _qa(appeared=True, competitors=["Joe's Plumbing", "Bob's Plumbing"]),
            _qa(appeared=True, competitors=["Joe's Plumbing"]),
            _qa(appeared=False),
        ],
        judge_cost_usd=Decimal("0.015"),
        n_judged=3,
        n_heuristic_only=0,
        errors=[],
    )
    fake = AsyncMock(return_value=("r1", result))
    monkeypatch.setattr("aeo.orchestrate.driver.run_analyze", fake)
    return fake


def test_cli_analyze_dispatches_to_driver(patched_driver: AsyncMock) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", "--run-id", "r1"])
    assert result.exit_code == 0, result.stdout
    patched_driver.assert_awaited_once()
    kwargs = patched_driver.await_args.kwargs
    assert kwargs["run_id"] == "r1"
    assert kwargs["judge_sample_rate"] == 1.0


def test_cli_analyze_passes_sample_rate(patched_driver: AsyncMock) -> None:
    runner = CliRunner()
    result = runner.invoke(
        app, ["analyze", "--run-id", "r1", "--judge-sample-rate", "0.5"]
    )
    assert result.exit_code == 0, result.stdout
    assert patched_driver.await_args.kwargs["judge_sample_rate"] == 0.5


def test_cli_analyze_renders_summary(patched_driver: AsyncMock) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", "--run-id", "r1"])
    assert result.exit_code == 0
    out = result.stdout
    # Appearance count: 2 of 3 analyses appeared.
    assert "2" in out and "3" in out
    # Hallucination breakdown surfaces "phone".
    assert "phone" in out
    # Top competitor shows up.
    assert "Joe's Plumbing" in out


def test_cli_analyze_handles_run_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    from aeo.analyze.runner import AnalyzeRunNotFound

    async def _raises(**_kwargs):
        raise AnalyzeRunNotFound("nope")

    monkeypatch.setattr("aeo.orchestrate.driver.run_analyze", _raises)
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", "--run-id", "missing"])
    assert result.exit_code == 2
    assert "not found" in result.stdout.lower()
