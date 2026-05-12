"""LangGraph workflow for the AEO pipeline.

Phase 2 DAG: [start] → [crawl] → [audit] → [end]. Phase 3 extends to
[start] → [crawl] → [audit] → [simulate] → [end] when build_graph is
called with the simulate kwargs. Crawl/audit-only callers pass nothing
and get the original short DAG.

Checkpoint state is persisted via `SqliteSaver` so `aeo resume --run-id X`
can pick up after a mid-pipeline failure.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractContextManager, asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.orm import Session

from aeo.analyze.runner import JudgeClientFactory, run_analyze_for_run
from aeo.audit import runner as audit_runner
from aeo.crawl.ingest import Fetcher, crawl_site
from aeo.observe.logging import bind_run_id, get_logger
from aeo.persist.models import BusinessRow
from aeo.simulate.models.base import ModelClient
from aeo.simulate.runner import run_simulate
from aeo.types.workflow import WorkflowState

log = get_logger(__name__)

WorkflowNode = Callable[[WorkflowState], Awaitable[dict[str, Any]]]
ClientsFactory = Callable[[], list[ModelClient]]
SessionFactory = Callable[[], AbstractContextManager[Session]]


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


def make_simulate_node(
    *,
    clients_factory: ClientsFactory,
    vertical_path: Path,
    session_factory: SessionFactory,
) -> WorkflowNode:
    """Build the simulate node.

    Looks up `business_id` from `state.business.domain` via the session
    factory (the row is seeded by the driver before invoking the graph).
    Skips with a warn-log if `crawl_result` is missing or the business
    has no DB row yet.
    """

    async def simulate_node(state: WorkflowState) -> dict[str, Any]:
        with bind_run_id(state.run_id, module="orchestrate.simulate"):
            if state.crawl_result is None:
                log.warning("simulate_node_skipped_no_crawl_result")
                return {}
            with session_factory() as session:
                biz = (
                    session.query(BusinessRow).filter_by(domain=state.business.domain).one_or_none()
                )
                if biz is None:
                    log.warning(
                        "simulate_node_skipped_no_business",
                        domain=state.business.domain,
                    )
                    return {}
                clients = clients_factory()
                result = await run_simulate(
                    run_id=state.run_id,
                    business_id=biz.id,
                    business=state.business,
                    vertical_path=vertical_path,
                    clients=clients,
                    session=session,
                )
                log.info(
                    "simulate_node_completed",
                    sim_count=len(result.simulations),
                    cost_total_usd=str(result.cost_total_usd),
                )
            return {"simulation_results": result.simulations}

    return simulate_node


def make_analyze_node(
    *,
    judge_client_factory: JudgeClientFactory,
    judge_sample_rate: float,
    session_factory: SessionFactory,
) -> WorkflowNode:
    """Build the analyze node.

    Re-loads simulations from the DB by `state.run_id` rather than relying on
    `state.simulation_results` for ground truth — keeps analyze idempotent on
    DAG re-runs (LangGraph may replay a node after a crash with the same
    checkpointed state).
    """

    async def analyze_node(state: WorkflowState) -> dict[str, Any]:
        with bind_run_id(state.run_id, module="orchestrate.analyze"):
            if not state.simulation_results:
                log.warning("analyze_node_skipped_no_simulations")
                return {}
            result = await run_analyze_for_run(
                run_id=state.run_id,
                judge_sample_rate=judge_sample_rate,
                judge_client_factory=judge_client_factory,
                session_factory=session_factory,
            )
            log.info(
                "analyze_node_completed",
                n_judged=result.n_judged,
                n_heuristic_only=result.n_heuristic_only,
                judge_cost_usd=str(result.judge_cost_usd),
            )
        return {"analyses": result.analyses}

    return analyze_node


@asynccontextmanager
async def build_graph(
    *,
    fetcher: Fetcher,
    checkpoint_path: Path,
    crawl_max_depth: int = 3,
    crawl_max_pages: int = 500,
    simulate_clients_factory: ClientsFactory | None = None,
    simulate_vertical_path: Path | None = None,
    simulate_session_factory: SessionFactory | None = None,
    analyze_judge_client_factory: JudgeClientFactory | None = None,
    analyze_judge_sample_rate: float = 1.0,
    analyze_session_factory: SessionFactory | None = None,
) -> AsyncIterator[CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]]:
    """Build and compile the workflow with an AsyncSqliteSaver.

    When all three `simulate_*` kwargs are provided, the DAG runs through
    `crawl → audit → simulate`. When `analyze_judge_client_factory` is also
    provided alongside simulate, the DAG extends to
    `crawl → audit → simulate → analyze → END`. Otherwise the DAG ends at
    whichever stage was the last one configured.
    """
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    has_simulate = (
        simulate_clients_factory is not None
        and simulate_vertical_path is not None
        and simulate_session_factory is not None
    )
    has_analyze = has_simulate and analyze_judge_client_factory is not None
    async with aiosqlite.connect(str(checkpoint_path)) as conn:
        saver = AsyncSqliteSaver(conn)
        graph = StateGraph(WorkflowState)
        graph.add_node(
            "crawl",
            make_crawl_node(fetcher, max_depth=crawl_max_depth, max_pages=crawl_max_pages),
        )  # type: ignore[call-overload]
        graph.add_node("audit", make_audit_node())  # type: ignore[call-overload]
        graph.add_edge(START, "crawl")
        graph.add_edge("crawl", "audit")
        if has_simulate:
            assert simulate_clients_factory is not None
            assert simulate_vertical_path is not None
            assert simulate_session_factory is not None
            graph.add_node(
                "simulate",
                make_simulate_node(
                    clients_factory=simulate_clients_factory,
                    vertical_path=simulate_vertical_path,
                    session_factory=simulate_session_factory,
                ),
            )  # type: ignore[call-overload]
            graph.add_edge("audit", "simulate")
            if has_analyze:
                assert analyze_judge_client_factory is not None
                graph.add_node(
                    "analyze",
                    make_analyze_node(
                        judge_client_factory=analyze_judge_client_factory,
                        judge_sample_rate=analyze_judge_sample_rate,
                        session_factory=analyze_session_factory or simulate_session_factory,
                    ),
                )  # type: ignore[call-overload]
                graph.add_edge("simulate", "analyze")
                graph.add_edge("analyze", END)
            else:
                graph.add_edge("simulate", END)
        else:
            graph.add_edge("audit", END)
        yield graph.compile(checkpointer=saver)


__all__ = [
    "build_graph",
    "make_analyze_node",
    "make_audit_node",
    "make_crawl_node",
    "make_simulate_node",
]
