"""Console renderers for CLI subcommands.

Per CLAUDE.md §15.1: `cli.py` only parses args and dispatches to module
functions. All rendering (formatting, loops, status-color mapping) lives here.
"""

from __future__ import annotations

from collections import Counter

from rich.console import Console

from aeo.simulate.runner import RunSimulateResult
from aeo.types.analyze import AnalyzeResult
from aeo.types.audit import AuditResult
from aeo.types.crawl import CrawlResult

_STATUS_COLORS: dict[str, str] = {"pass": "green", "warn": "yellow", "fail": "red"}


def render_crawl_result(run_id: str, result: CrawlResult, console: Console) -> None:
    """Print a crawl summary plus an antibot warning if one was detected."""
    console.print(
        f"[green]crawl complete[/green] run_id={run_id} "
        f"platform={result.platform_id} pages={result.pages_succeeded}"
    )
    if result.antibot_block is not None:
        console.print(
            f"[yellow]antibot detected:[/yellow] {result.antibot_block.platform} "
            f"({result.antibot_block.signal})"
        )


def render_audit_result(run_id: str, result: AuditResult, console: Console) -> None:
    """Print the audit headline plus a per-check colored breakdown."""
    console.print(
        f"[green]audit complete[/green] run_id={run_id} "
        f"score={result.score_total:.1f}/100 band={result.band}"
    )
    for cr in result.check_results:
        color = _STATUS_COLORS.get(cr.status, "white")
        console.print(
            f"  [{color}]{cr.status:<4}[/{color}] "
            f"{cr.checker_id:<20} {cr.points_earned:>5.1f}/{cr.points_possible:.0f}"
        )


def render_analysis_results(run_id: str, result: AnalyzeResult, console: Console) -> None:
    """Render an analyze run's headline numbers + hallucination + competitor tables."""
    total = len(result.analyses)
    appeared = sum(1 for a in result.analyses if a.appeared)
    console.print(
        f"[green]analyze complete[/green] run_id={run_id} "
        f"appeared={appeared}/{total} judged={result.n_judged} "
        f"heuristic_only={result.n_heuristic_only} "
        f"judge_cost=${result.judge_cost_usd:.4f}"
    )
    if result.errors:
        console.print(f"[yellow]errors:[/yellow] {len(result.errors)}")

    hallucinations_by_type: Counter[str] = Counter(
        h.claim_type for a in result.analyses for h in a.hallucinations
    )
    if hallucinations_by_type:
        console.print("\n[bold]hallucinations[/bold]")
        for claim_type, count in hallucinations_by_type.most_common():
            console.print(f"  {claim_type:<10} {count}")

    competitor_freq: Counter[str] = Counter(
        c.name for a in result.analyses for c in a.competitors_mentioned
    )
    if competitor_freq:
        console.print("\n[bold]top competitors[/bold]")
        for name, count in competitor_freq.most_common(10):
            console.print(f"  {count:>3}  {name}")


def render_simulate_result(run_id: str, result: RunSimulateResult, console: Console) -> None:
    """Render a `RunSimulateResult` — dry-run prints projection, live prints totals."""
    if result.dry_run:
        console.print(
            f"[yellow]dry-run[/yellow] queries={result.queries_planned} "
            f"projected_cost=${result.projected_cost_usd:.4f}"
        )
        for model_id, cost in result.estimate.per_model.items():
            console.print(f"  {model_id:<24} ${cost:.4f}")
        return
    console.print(
        f"[green]simulate complete[/green] run_id={run_id} "
        f"sims={len(result.simulations)} cost=${result.cost_total_usd:.4f} "
        f"errors={len(result.errors)}"
    )
