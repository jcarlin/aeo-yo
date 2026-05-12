"""Typer CLI — the only entrypoint to AEO.

Per PRD §15 invariant 1: no business logic here. CLI parses args and delegates
to module functions. Subcommands declared before their owning phase raise
typer.Exit(code=2) with a clear "implemented in phase N" message — this is
documented CLI scaffolding, not module stubbing.
"""

from __future__ import annotations

import asyncio

import typer
from rich.console import Console

from aeo import __version__

app = typer.Typer(
    name="aeo",
    help="Agentic Engine Optimization platform — audit, simulate, remediate, report.",
    no_args_is_help=True,
    rich_markup_mode="rich",
    pretty_exceptions_enable=False,
)

console = Console(stderr=False)


def _not_yet(phase: int, what: str) -> None:
    console.print(f"[yellow]Not yet implemented:[/yellow] {what} (arrives in phase {phase}).")
    raise typer.Exit(code=2)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"aeo {__version__}")
        raise typer.Exit()


@app.callback()
def root(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """AEO root callback. Use `aeo <command> --help` for subcommand details."""


@app.command()
def scan(
    url: str = typer.Option(..., "--url", help="Target site URL."),
    vertical: str = typer.Option(..., "--vertical", help="Business vertical (e.g., plumbing)."),
    city: str = typer.Option(..., "--city", help="City for query interpolation."),
    neighborhood: str | None = typer.Option(None, "--neighborhood"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Project cost; make no LLM calls."),
) -> None:
    """End-to-end scan: crawl + audit + simulate + analyze + remediate + report."""
    _not_yet(8, "aeo scan (full pipeline)")


@app.command()
def crawl(
    url: str = typer.Option(..., "--url"),
    vertical: str = typer.Option("unknown", "--vertical"),
    city: str = typer.Option("unknown", "--city"),
    state: str | None = typer.Option(None, "--state"),
    max_depth: int = typer.Option(3, "--max-depth"),
    max_pages: int = typer.Option(500, "--max-pages"),
) -> None:
    """Crawl a site and snapshot it to disk + DB."""
    from aeo.crawl.fetch import ProductionFetcher
    from aeo.orchestrate.driver import run_crawl

    fetcher = ProductionFetcher.default()
    run_id, result = asyncio.run(
        run_crawl(
            url=url,
            vertical=vertical,
            city=city,
            state=state,
            fetcher=fetcher,
            max_depth=max_depth,
            max_pages=max_pages,
        )
    )
    console.print(
        f"[green]crawl complete[/green] run_id={run_id} "
        f"platform={result.platform_id} pages={result.pages_succeeded}"
    )
    if result.antibot_block is not None:
        console.print(
            f"[yellow]antibot detected:[/yellow] {result.antibot_block.platform} "
            f"({result.antibot_block.signal})"
        )


@app.command()
def audit(
    url: str = typer.Option(..., "--url"),
    vertical: str = typer.Option("unknown", "--vertical"),
    city: str = typer.Option("unknown", "--city"),
    state: str | None = typer.Option(None, "--state"),
    max_depth: int = typer.Option(2, "--max-depth"),
    max_pages: int = typer.Option(50, "--max-pages"),
) -> None:
    """Run AEO audit checkers against a crawled site."""
    from aeo.crawl.fetch import ProductionFetcher
    from aeo.orchestrate.driver import run_audit

    fetcher = ProductionFetcher.default()
    run_id, audit_result = asyncio.run(
        run_audit(
            url=url,
            vertical=vertical,
            city=city,
            state=state,
            fetcher=fetcher,
            max_depth=max_depth,
            max_pages=max_pages,
        )
    )
    console.print(
        f"[green]audit complete[/green] run_id={run_id} "
        f"score={audit_result.score_total:.1f}/100 band={audit_result.band}"
    )
    for cr in audit_result.check_results:
        status_color = {"pass": "green", "warn": "yellow", "fail": "red"}.get(cr.status, "white")
        console.print(
            f"  [{status_color}]{cr.status:<4}[/{status_color}] "
            f"{cr.checker_id:<20} {cr.points_earned:>5.1f}/{cr.points_possible:.0f}"
        )


@app.command()
def simulate(
    domain: str = typer.Option(..., "--domain"),
    queries: int = typer.Option(50, "--queries"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Run LLM query bank against multiple models with grounding."""
    _not_yet(3, "aeo simulate")


@app.command()
def analyze(
    run_id: str = typer.Option(..., "--run-id"),
    judge_sample_rate: float = typer.Option(1.0, "--judge-sample-rate"),
) -> None:
    """LLM-as-judge analysis of simulation responses."""
    _not_yet(4, "aeo analyze")


@app.command()
def remediate(domain: str = typer.Option(..., "--domain")) -> None:
    """Generate remediation asset bundle (llms.txt, robots.txt, etc.)."""
    _not_yet(6, "aeo remediate")


@app.command()
def report(
    run_id: str = typer.Option(..., "--run-id"),
    report_type: str = typer.Option(
        "audit",
        "--type",
        help="audit | visibility | remediation | diff",
    ),
) -> None:
    """Render a sales-grade PDF report."""
    _not_yet(7, "aeo report")


@app.command()
def batch(
    csv_input: str = typer.Argument(..., metavar="CSV"),
    concurrency: int = typer.Option(3, "--concurrency"),
    budget_cap: float = typer.Option(500.0, "--budget-cap"),
) -> None:
    """Process a CSV of businesses in parallel with a budget cap."""
    _not_yet(8, "aeo batch")


@app.command()
def resume(run_id: str = typer.Option(..., "--run-id")) -> None:
    """Resume an interrupted workflow from its last successful checkpoint."""
    from aeo.crawl.fetch import ProductionFetcher
    from aeo.orchestrate.driver import resume_run

    fetcher = ProductionFetcher.default()
    result = asyncio.run(resume_run(run_id=run_id, fetcher=fetcher))
    if result is None:
        console.print(f"[yellow]no crawl result restored for run {run_id}[/yellow]")
        raise typer.Exit(code=1)
    console.print(
        f"[green]resume complete[/green] run_id={run_id} pages={result.pages_succeeded}"
    )


@app.command()
def replay(
    run_id: str = typer.Option(..., "--run-id"),
    rerun_stage: str = typer.Option("analyze", "--rerun-stage"),
) -> None:
    """Recompute later workflow stages on existing earlier-stage data."""
    _not_yet(8, "aeo replay")


@app.command()
def costs(month: str = typer.Option(..., "--month", help="YYYY-MM")) -> None:
    """Show monthly cost breakdown by model and vertical."""
    _not_yet(8, "aeo costs")


show_app = typer.Typer(help="Inspect database contents.", no_args_is_help=True)
app.add_typer(show_app, name="show")


@show_app.command("business")
def show_business(domain: str = typer.Option(..., "--domain")) -> None:
    """Show business record."""
    _not_yet(8, "aeo show business")


@show_app.command("run")
def show_run(run_id: str = typer.Option(..., "--id")) -> None:
    """Show run record."""
    _not_yet(8, "aeo show run")


@show_app.command("simulations")
def show_simulations(
    domain: str | None = typer.Option(None, "--domain"),
    query: str | None = typer.Option(None, "--query"),
    since: str | None = typer.Option(None, "--since"),
    orphans: bool = typer.Option(False, "--orphans"),
) -> None:
    """Inspect simulation rows (longitudinal queries supported)."""
    _not_yet(8, "aeo show simulations")


intel_app = typer.Typer(help="Cross-run competitive intelligence.", no_args_is_help=True)
app.add_typer(intel_app, name="intel")


@intel_app.command("leaderboard")
def intel_leaderboard(
    vertical: str = typer.Option(..., "--vertical"),
    city: str = typer.Option(..., "--city"),
    top: int = typer.Option(10, "--top"),
) -> None:
    """Top-N businesses surfacing in LLM responses for (vertical, city)."""
    _not_yet(5, "aeo intel leaderboard")


@intel_app.command("competitors")
def intel_competitors(domain: str = typer.Option(..., "--domain")) -> None:
    """Competitors out-ranking the target business across all runs."""
    _not_yet(5, "aeo intel competitors")


bank_app = typer.Typer(help="Query bank management.", no_args_is_help=True)
app.add_typer(bank_app, name="bank")


@bank_app.command("list")
def bank_list(vertical: str = typer.Option(..., "--vertical")) -> None:
    """List query templates for a vertical."""
    _not_yet(8, "aeo bank list")


@bank_app.command("validate")
def bank_validate(path: str = typer.Argument(..., metavar="YAML_PATH")) -> None:
    """Validate a vertical YAML file against the schema."""
    _not_yet(8, "aeo bank validate")


@bank_app.command("suggest")
def bank_suggest(vertical: str = typer.Option(..., "--vertical")) -> None:
    """Propose new query templates from accumulated branded-query corpus (LLM-driven)."""
    _not_yet(9, "aeo bank suggest")


@app.command()
def prune(older_than: str = typer.Option("180d", "--older-than")) -> None:
    """Prune old snapshots from disk."""
    _not_yet(8, "aeo prune")


if __name__ == "__main__":  # pragma: no cover
    app()
