"""Console renderers for CLI subcommands.

Per CLAUDE.md §15.1: `cli.py` only parses args and dispatches to module
functions. All rendering (formatting, loops, status-color mapping) lives here.
"""

from __future__ import annotations

from rich.console import Console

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
