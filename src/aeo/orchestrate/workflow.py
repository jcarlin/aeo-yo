"""LangGraph workflow for the AEO pipeline.

Phase 2 DAG: [start] → [crawl] → [audit] → [end]. Later phases extend by
adding nodes ([simulate], [analyze], [intel], [remediate], [report]). Each
node delegates to a pure module so production and tests share orchestration.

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

from aeo.audit import runner as audit_runner
from aeo.crawl.ingest import Fetcher, crawl_site
from aeo.observe.logging import bind_run_id, get_logger
from aeo.types.workflow import WorkflowState

log = get_logger(__name__)

WorkflowNode = Callable[[WorkflowState], Awaitable[dict[str, Any]]]


def make_crawl_node(fetcher: Fetcher, *, max_depth: int, max_pages: int) -> WorkflowNode:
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


def make_audit_node() -> WorkflowNode:
    """Build an async LangGraph node that runs the audit on `state.crawl_result`."""

    async def audit_node(state: WorkflowState) -> dict[str, Any]:
        with bind_run_id(state.run_id, module="orchestrate.audit"):
            if state.crawl_result is None:
                log.warning("audit_node_skipped_no_crawl_result")
                return {}
            audit_result = audit_runner.run_audit(state.crawl_result, run_id=state.run_id)
            log.info(
                "audit_node_completed",
                score_total=audit_result.score_total,
                band=audit_result.band,
            )
            return {"audit_result": audit_result}

    return audit_node


@asynccontextmanager
async def build_graph(
    *,
    fetcher: Fetcher,
    checkpoint_path: Path,
    crawl_max_depth: int = 3,
    crawl_max_pages: int = 500,
) -> AsyncIterator[CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]]:
    """Build and compile the Phase 2 workflow with an AsyncSqliteSaver.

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
        graph.add_node("audit", make_audit_node())  # type: ignore[call-overload]
        graph.add_edge(START, "crawl")
        graph.add_edge("crawl", "audit")
        graph.add_edge("audit", END)
        yield graph.compile(checkpointer=saver)


__all__ = ["build_graph", "make_audit_node", "make_crawl_node"]
