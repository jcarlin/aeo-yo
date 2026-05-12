"""LangGraph workflow with the Phase 1 crawl node (`aeo.orchestrate.workflow`).

Verifies the [start] → [crawl] → [end] DAG runs end-to-end against a
FileFetcher and that the SqliteSaver checkpoint records the crawl result.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from aeo.crawl.ingest import FileFetcher
from aeo.orchestrate import workflow
from aeo.types.business import BusinessProfile, Location
from aeo.types.workflow import WorkflowState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


def _state_for(fixture: str, run_id: str) -> WorkflowState:
    return WorkflowState(
        run_id=run_id,
        business=BusinessProfile(
            domain=f"{fixture}.example",
            name=fixture.replace("_", " ").title(),
            vertical="generic",
            location=Location(city="Denver", state="CO"),
        ),
        vertical="generic",
        location=Location(city="Denver", state="CO"),
        started_at=datetime.now(UTC),
    )


async def test_crawl_node_runs_via_orchestrator_and_returns_result(tmp_data_dir: Path) -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        config = {"configurable": {"thread_id": "run-wp-1"}}
        state_in = _state_for("wordpress", "run-wp-1")
        result = await graph.ainvoke(state_in, config=config)

    assert result["crawl_result"] is not None
    assert result["crawl_result"].pages_succeeded == 1
    assert result["crawl_result"].business_facts.phone is not None


async def test_crawl_node_checkpoint_recoverable(tmp_data_dir: Path) -> None:
    """After the run completes, the SqliteSaver retains state we can re-read."""
    fetcher = FileFetcher(url_to_fixture_dir={"https://raw_html.example/": FIXTURES / "raw_html"})
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"
    config = {"configurable": {"thread_id": "run-raw-1"}}

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        await graph.ainvoke(_state_for("raw_html", "run-raw-1"), config=config)

    # Re-open the saver — the checkpoint must be on-disk and rehydratable.
    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        snap = await graph.aget_state(config=config)

    assert snap is not None
    assert snap.values["crawl_result"] is not None
    assert snap.values["crawl_result"].domain == "raw_html.example"
