"""LangGraph workflow for the AEO pipeline.

Phase 1 DAG: [start] → [crawl] → [end]. Later phases extend by adding
nodes ([audit], [simulate], [analyze], [intel], [remediate], [report]).
The crawl node delegates to `aeo.crawl.ingest.crawl_site` using an injected
Fetcher so production and tests share the same orchestration.

Checkpoint state is persisted via `SqliteSaver` so `aeo resume --run-id X`
can pick up after a mid-pipeline failure.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from aeo.crawl.ingest import Fetcher, crawl_site
from aeo.observe.logging import bind_run_id, get_logger
from aeo.types.workflow import WorkflowState

log = get_logger(__name__)

CrawlNode = Callable[[WorkflowState], Awaitable[dict[str, Any]]]


def make_crawl_node(fetcher: Fetcher, *, max_depth: int, max_pages: int) -> CrawlNode:
    """Build an async LangGraph node bound to a specific fetcher."""

    async def crawl_node(state: WorkflowState) -> dict[str, Any]:
        with bind_run_id(state.run_id, module="orchestrate.crawl"):
            log.info("crawl_node_starting", domain=state.business.domain)
            crawl_result = await crawl_site(
                url=f"https://{state.business.domain}/",
                run_id=state.run_id,
                fetcher=fetcher,
                max_depth=max_depth,
                max_pages=max_pages,
            )
            log.info(
                "crawl_node_completed",
                pages_succeeded=crawl_result.pages_succeeded,
                antibot=crawl_result.antibot_block is not None,
            )
            return {"crawl_result": crawl_result}

    return crawl_node


@asynccontextmanager
async def build_graph(
    *,
    fetcher: Fetcher,
    checkpoint_path: Path,
    crawl_max_depth: int = 3,
    crawl_max_pages: int = 500,
) -> AsyncIterator[CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]]:
    """Build and compile the Phase 1 workflow with an AsyncSqliteSaver.

    Yielded as an async context manager so the aiosqlite connection
    closes cleanly when the caller is done.
    """
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(checkpoint_path)) as conn:
        saver = AsyncSqliteSaver(conn)
        graph = StateGraph(WorkflowState)
        graph.add_node(
            "crawl",
            make_crawl_node(fetcher, max_depth=crawl_max_depth, max_pages=crawl_max_pages),
        )  # type: ignore[call-overload]  # LangGraph's overload set is too narrow under strict mypy
        graph.add_edge(START, "crawl")
        graph.add_edge("crawl", END)
        yield graph.compile(checkpointer=saver)


__all__ = ["build_graph", "make_crawl_node"]
