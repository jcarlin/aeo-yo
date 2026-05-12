"""LangGraph simulate node — consumes audit-ready state, returns simulation_results."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from aeo.orchestrate.workflow import make_simulate_node
from aeo.persist.models import BusinessRow, RunRow
from aeo.types.business import Location
from aeo.types.crawl import CrawlResult
from aeo.types.workflow import WorkflowState


def _crawl_result(domain: str, snapshot_dir: Path) -> CrawlResult:
    now = datetime.now(UTC)
    return CrawlResult(
        run_id="r-sim-node-1",
        domain=domain,
        snapshot_dir=snapshot_dir,
        crawl_duration_ms=100,
        pages_attempted=1,
        pages_succeeded=1,
        started_at=now,
        completed_at=now,
    )


async def test_simulate_node_returns_simulation_results(
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    fake_client,
) -> None:
    # Seed the business + run so the node's lookup succeeds and the runner can
    # write SimulationRows.
    biz = BusinessRow(domain="example.com", name="Acme", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="r-sim-node-1", business_id=biz.id))
    in_memory_db.flush()

    yaml_path = tmp_vertical_yaml(templates={"direct": ["best plumber {city}"]})

    @contextmanager
    def session_factory():
        yield in_memory_db

    business = make_business()
    state = WorkflowState(
        run_id="r-sim-node-1",
        business=business,
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        crawl_result=_crawl_result(business.domain, tmp_data_dir),
    )

    node = make_simulate_node(
        clients_factory=lambda: [fake_client],
        vertical_path=yaml_path,
        session_factory=session_factory,
    )
    result = await node(state)
    assert "simulation_results" in result
    sims = result["simulation_results"]
    assert len(sims) == 1
    assert sims[0].provider == "anthropic"


async def test_simulate_node_skips_when_no_crawl_result(
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    fake_client,
) -> None:
    yaml_path = tmp_vertical_yaml()

    @contextmanager
    def session_factory():
        yield in_memory_db

    state = WorkflowState(
        run_id="r-sim-node-skip",
        business=make_business(),
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        crawl_result=None,
    )
    node = make_simulate_node(
        clients_factory=lambda: [fake_client],
        vertical_path=yaml_path,
        session_factory=session_factory,
    )
    result = await node(state)
    assert result == {}


async def test_simulate_node_skips_when_business_not_in_db(
    in_memory_db,
    tmp_data_dir,
    make_business,
    tmp_vertical_yaml,
    fake_client,
) -> None:
    # No BusinessRow seeded — node should warn and return empty.
    yaml_path = tmp_vertical_yaml()

    @contextmanager
    def session_factory():
        yield in_memory_db

    business = make_business(domain="not-in-db.example")
    state = WorkflowState(
        run_id="r-sim-node-nobiz",
        business=business,
        vertical="plumbing",
        location=Location(city="Denver", state="CO"),
        crawl_result=_crawl_result(business.domain, tmp_data_dir),
    )
    node = make_simulate_node(
        clients_factory=lambda: [fake_client],
        vertical_path=yaml_path,
        session_factory=session_factory,
    )
    result = await node(state)
    assert result == {}
