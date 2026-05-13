"""Checkpoint resume semantics for the Phase 1 workflow.

Verifies that:
  - On a node failure, the graph state stays at the pre-failure checkpoint.
  - Re-invoking with the same `thread_id` against the same SQLite checkpoint
    DB picks up and re-runs the failed node (and completes when the failure
    is no longer present).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aeo.crawl.ingest import FileFetcher, RawFetch
from aeo.orchestrate import workflow
from aeo.types.business import BusinessProfile, Location
from aeo.types.workflow import WorkflowState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


class _OnceFailFetcher:
    """Fetcher that raises on its first call, then delegates to a wrapped fetcher."""

    def __init__(self, wrapped: FileFetcher) -> None:
        self._wrapped = wrapped
        self._calls = 0

    async def fetch(
        self,
        url: str,
        *,
        render: bool,
        request_headers: dict[str, str] | None = None,
    ) -> RawFetch | None:
        self._calls += 1
        if self._calls == 1:
            raise RuntimeError("simulated network failure")
        return await self._wrapped.fetch(
            url, render=render, request_headers=request_headers
        )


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


async def test_kill_mid_node_then_resume_restores_and_completes(tmp_data_dir: Path) -> None:
    fixture = "raw_html"
    url = f"https://{fixture}.example/"
    backing = FileFetcher(url_to_fixture_dir={url: FIXTURES / fixture})
    flaky = _OnceFailFetcher(backing)
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"
    config = {"configurable": {"thread_id": "run-resume-1"}}

    # First attempt: the fetcher raises mid-crawl. The graph propagates.
    async with workflow.build_graph(
        fetcher=flaky,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        with pytest.raises(RuntimeError, match="simulated network failure"):
            await graph.ainvoke(_state_for(fixture, "run-resume-1"), config=config)

        # After the failure: no crawl_result in state.
        snap_after_fail = await graph.aget_state(config=config)
        crawl_result = snap_after_fail.values.get("crawl_result")
        assert crawl_result is None

    # Resume: build a fresh graph (same checkpoint file). Re-invoke with the
    # same thread_id; the flaky fetcher's call counter is still >1 so it now
    # succeeds.
    async with workflow.build_graph(
        fetcher=flaky,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        result = await graph.ainvoke(None, config=config)

    assert result["crawl_result"] is not None
    assert result["crawl_result"].business_facts.phone is not None
