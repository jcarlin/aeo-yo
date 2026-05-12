"""High-level drivers used by the CLI.

Per PRD §15 invariant 1: `cli.py` only parses args and calls into here.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from langchain_core.runnables import RunnableConfig
from sqlalchemy.orm import Session

from aeo.analyze.runner import JudgeClientFactory, run_analyze_for_run
from aeo.audit.persist import persist_audit
from aeo.config import APIKeys, settings
from aeo.crawl.ingest import Fetcher
from aeo.crawl.snapshot import persist_crawl
from aeo.observe.budget import CostEstimate, estimate_simple
from aeo.observe.logging import bind_run_id, get_logger
from aeo.orchestrate.checkpoints import checkpoint_path_for, thread_config
from aeo.orchestrate.workflow import build_graph
from aeo.persist.db import get_session
from aeo.persist.models import BusinessRow, RunRow
from aeo.simulate.exceptions import BusinessNotFoundError, VerticalConfigError
from aeo.simulate.models import build_clients
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models.judge import JudgeClient
from aeo.simulate.models_config import load_models_config
from aeo.simulate.runner import RunSimulateResult
from aeo.simulate.runner import run_simulate as _runner_run_simulate
from aeo.types.analyze import AnalyzeResult
from aeo.types.audit import AuditResult
from aeo.types.business import BusinessProfile, Location
from aeo.types.crawl import CrawlResult
from aeo.types.simulate import ModelResponse
from aeo.types.workflow import WorkflowState

log = get_logger(__name__)


def _vertical_yaml_path(vertical: str) -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "config" / "verticals" / f"{vertical}.yaml"


async def run_crawl(
    *,
    url: str,
    vertical: str,
    city: str,
    state: str | None,
    fetcher: Fetcher,
    max_depth: int = 3,
    max_pages: int = 500,
) -> tuple[str, CrawlResult]:
    """Crawl one URL end-to-end and persist results. Returns (run_id, CrawlResult)."""
    domain = urlparse(url).netloc or url
    run_id = uuid.uuid4().hex

    with bind_run_id(run_id, module="orchestrate.driver"):
        log.info("crawl_run_starting", url=url, run_id=run_id, vertical=vertical)
        with get_session() as session:
            business = _upsert_business(
                session, domain=domain, vertical=vertical, city=city, state=state
            )
            session.add(RunRow(id=run_id, business_id=business.id))
            session.flush()
            business_id = business.id

        initial = WorkflowState(
            run_id=run_id,
            business=BusinessProfile(
                domain=domain,
                name=domain,
                vertical=vertical,
                location=Location(city=city, state=state),
            ),
            vertical=vertical,
            location=Location(city=city, state=state),
            started_at=datetime.now(UTC),
        )

        async with build_graph(
            fetcher=fetcher,
            checkpoint_path=checkpoint_path_for(run_id),
            crawl_max_depth=max_depth,
            crawl_max_pages=max_pages,
        ) as graph:
            cfg: RunnableConfig = thread_config(run_id)  # type: ignore[assignment]
            final = await graph.ainvoke(initial, config=cfg)

        crawl_result: CrawlResult = final["crawl_result"]
        with get_session() as session:
            persist_crawl(
                session=session,
                business_id=business_id,
                run_id=run_id,
                crawl_result=crawl_result,
            )
        log.info(
            "crawl_run_completed",
            run_id=run_id,
            pages=crawl_result.pages_succeeded,
            antibot=crawl_result.antibot_block is not None,
        )
        return run_id, crawl_result


async def run_audit(
    *,
    url: str,
    vertical: str,
    city: str,
    state: str | None,
    fetcher: Fetcher,
    max_depth: int = 3,
    max_pages: int = 500,
) -> tuple[str, AuditResult]:
    """Crawl + audit one URL end-to-end and persist results.

    Returns (run_id, AuditResult).
    """
    domain = urlparse(url).netloc or url
    run_id = uuid.uuid4().hex

    with bind_run_id(run_id, module="orchestrate.driver.audit"):
        log.info("audit_run_starting", url=url, run_id=run_id, vertical=vertical)
        with get_session() as session:
            business = _upsert_business(
                session, domain=domain, vertical=vertical, city=city, state=state
            )
            session.add(RunRow(id=run_id, business_id=business.id))
            session.flush()
            business_id = business.id

        initial = WorkflowState(
            run_id=run_id,
            business=BusinessProfile(
                domain=domain,
                name=domain,
                vertical=vertical,
                location=Location(city=city, state=state),
            ),
            vertical=vertical,
            location=Location(city=city, state=state),
            started_at=datetime.now(UTC),
        )

        async with build_graph(
            fetcher=fetcher,
            checkpoint_path=checkpoint_path_for(run_id),
            crawl_max_depth=max_depth,
            crawl_max_pages=max_pages,
        ) as graph:
            cfg: RunnableConfig = thread_config(run_id)  # type: ignore[assignment]
            final = await graph.ainvoke(initial, config=cfg)

        crawl_result: CrawlResult = final["crawl_result"]
        audit_result: AuditResult = final["audit_result"]
        with get_session() as session:
            persist_crawl(
                session=session,
                business_id=business_id,
                run_id=run_id,
                crawl_result=crawl_result,
            )
            persist_audit(session=session, audit=audit_result)
        log.info(
            "audit_run_completed",
            run_id=run_id,
            score_total=audit_result.score_total,
            band=audit_result.band,
        )
        return run_id, audit_result


async def resume_run(*, run_id: str, fetcher: Fetcher) -> CrawlResult | None:
    """Resume a previously interrupted run from its SQLite checkpoint."""
    with bind_run_id(run_id, module="orchestrate.driver.resume"):
        log.info("resume_run_starting", run_id=run_id)
        async with build_graph(
            fetcher=fetcher,
            checkpoint_path=checkpoint_path_for(run_id),
        ) as graph:
            cfg: RunnableConfig = thread_config(run_id)  # type: ignore[assignment]
            final = await graph.ainvoke(None, config=cfg)
        if isinstance(final, dict):
            value = final.get("crawl_result")
            return value if isinstance(value, CrawlResult) else None
        return None


def _upsert_business(
    session: Session,
    *,
    domain: str,
    vertical: str,
    city: str,
    state: str | None,
) -> BusinessRow:
    """Idempotent business row creation. Same domain -> same row across runs."""
    existing: BusinessRow | None = session.query(BusinessRow).filter_by(domain=domain).one_or_none()
    if existing is not None:
        return existing
    row = BusinessRow(domain=domain, name=domain, vertical=vertical, city=city, state=state)
    session.add(row)
    session.flush()
    return row


async def run_simulate(
    *,
    url: str | None = None,
    domain: str | None = None,
    vertical: str,
    city: str = "unknown",
    state: str | None = None,
    neighborhood: str | None = None,
    fetcher: Fetcher | None = None,
    models: list[str] | None = None,
    dry_run: bool = False,
    yes: bool = False,
    force: bool = False,
    max_depth: int = 2,
    max_pages: int = 50,
) -> tuple[str, RunSimulateResult]:
    """Run the simulate stage.

    `url` triggers the full DAG (crawl → audit → simulate).
    `domain` loads the existing business and runs simulate only.
    Exactly one of the two must be provided.
    """
    if (url is None) == (domain is None):
        raise ValueError("exactly one of url or domain is required")

    vertical_path = _vertical_yaml_path(vertical)
    if not vertical_path.exists():
        raise VerticalConfigError(
            path=str(vertical_path), reason=f"vertical '{vertical}' yaml not found"
        )

    requested = models or list(settings.simulate.default_models)
    models_cfg = load_models_config()
    clients = build_clients(
        models_cfg,
        requested_ids=requested,
        api_keys=APIKeys(),
        skip_missing=True,
    )

    run_id = uuid.uuid4().hex

    if domain is not None:
        return run_id, await _run_simulate_cached(
            run_id=run_id,
            domain=domain,
            vertical=vertical,
            city=city,
            state=state,
            neighborhood=neighborhood,
            clients=clients,
            vertical_path=vertical_path,
            dry_run=dry_run,
            yes=yes,
            force=force,
        )

    assert url is not None
    return run_id, await _run_simulate_url(
        run_id=run_id,
        url=url,
        vertical=vertical,
        city=city,
        state=state,
        neighborhood=neighborhood,
        fetcher=fetcher,
        clients=clients,
        vertical_path=vertical_path,
        dry_run=dry_run,
        yes=yes,
        force=force,
        max_depth=max_depth,
        max_pages=max_pages,
    )


async def _run_simulate_cached(
    *,
    run_id: str,
    domain: str,
    vertical: str,
    city: str,
    state: str | None,
    neighborhood: str | None,
    clients: list[ModelClient],
    vertical_path: Path,
    dry_run: bool,
    yes: bool,
    force: bool,
) -> RunSimulateResult:
    """Resolve the business from a prior crawl, then run simulate directly."""
    with bind_run_id(run_id, module="orchestrate.driver.simulate_cached"):
        with get_session() as session:
            biz = session.query(BusinessRow).filter_by(domain=domain).one_or_none()
            if biz is None:
                raise BusinessNotFoundError(domain=domain)
            session.add(RunRow(id=run_id, business_id=biz.id))
            session.flush()
            business_id = biz.id
            business = BusinessProfile(
                domain=biz.domain,
                name=biz.name,
                vertical=vertical,
                location=Location(
                    city=biz.city,
                    state=biz.state,
                    neighborhood=neighborhood,
                ),
            )

        log.info(
            "simulate_cached_starting",
            domain=domain,
            models=[c.model_id for c in clients],
            dry_run=dry_run,
        )
        with get_session() as session:
            result = await _runner_run_simulate(
                run_id=run_id,
                business_id=business_id,
                business=business,
                vertical_path=vertical_path,
                clients=clients,
                session=session,
                dry_run=dry_run,
                yes=yes,
                force=force,
            )
        log.info(
            "simulate_cached_complete",
            sim_count=len(result.simulations),
            cost_total_usd=str(result.cost_total_usd),
        )
        return result


async def _run_simulate_url(
    *,
    run_id: str,
    url: str,
    vertical: str,
    city: str,
    state: str | None,
    neighborhood: str | None,
    fetcher: Fetcher | None,
    clients: list[ModelClient],
    vertical_path: Path,
    dry_run: bool,
    yes: bool,
    force: bool,
    max_depth: int,
    max_pages: int,
) -> RunSimulateResult:
    """Full DAG: crawl → audit → simulate. For dry-run, short-circuits before any I/O."""
    domain = urlparse(url).netloc or url

    with bind_run_id(run_id, module="orchestrate.driver.simulate_url"):
        with get_session() as session:
            biz = _upsert_business(
                session, domain=domain, vertical=vertical, city=city, state=state
            )
            session.add(RunRow(id=run_id, business_id=biz.id))
            session.flush()
            business_id = biz.id

        business = BusinessProfile(
            domain=domain,
            name=domain,
            vertical=vertical,
            location=Location(city=city, state=state, neighborhood=neighborhood),
        )

        if dry_run:
            # Skip crawl + audit entirely; just price the simulate stage.
            with get_session() as session:
                return await _runner_run_simulate(
                    run_id=run_id,
                    business_id=business_id,
                    business=business,
                    vertical_path=vertical_path,
                    clients=clients,
                    session=session,
                    dry_run=True,
                    yes=yes,
                    force=force,
                )

        if fetcher is None:
            raise ValueError("fetcher is required for non-dry-run URL path")

        initial = WorkflowState(
            run_id=run_id,
            business=business,
            vertical=vertical,
            location=Location(city=city, state=state),
            started_at=datetime.now(UTC),
        )

        async with build_graph(
            fetcher=fetcher,
            checkpoint_path=checkpoint_path_for(run_id),
            crawl_max_depth=max_depth,
            crawl_max_pages=max_pages,
            simulate_clients_factory=lambda: clients,
            simulate_vertical_path=vertical_path,
            simulate_session_factory=get_session,
        ) as graph:
            cfg: RunnableConfig = thread_config(run_id)  # type: ignore[assignment]
            final = await graph.ainvoke(initial, config=cfg)

        crawl_result: CrawlResult = final["crawl_result"]
        audit_result: AuditResult = final["audit_result"]
        sims: list[ModelResponse] = list(final.get("simulation_results") or [])

        with get_session() as session:
            persist_crawl(
                session=session,
                business_id=business_id,
                run_id=run_id,
                crawl_result=crawl_result,
            )
            persist_audit(session=session, audit=audit_result)
            run_row = session.get(RunRow, run_id)
            cost_total = run_row.cost_total_usd if run_row else Decimal("0")

        models_for_estimate = {
            c.model_id: (c.spec.cost_input_per_mtok, c.spec.cost_output_per_mtok) for c in clients
        }
        queries_planned = len(sims) // max(len(clients), 1)
        estimate: CostEstimate = estimate_simple(
            query_count=queries_planned, models=models_for_estimate
        )
        return RunSimulateResult(
            run_id=run_id,
            queries_planned=queries_planned,
            simulations=sims,
            cost_total_usd=cost_total,
            projected_cost_usd=estimate.total_usd,
            estimate=estimate,
            errors=[],
            dry_run=False,
        )


async def run_analyze(
    *,
    run_id: str,
    judge_sample_rate: float = 1.0,
    judge_client_factory: JudgeClientFactory | None = None,
    dry_run: bool = False,
) -> tuple[str, AnalyzeResult]:
    """Drive the analyze stage. Symmetric with `run_simulate`.

    Standalone CLI bypasses the LangGraph DAG and re-judges existing
    SimulationRows for `run_id` directly. Re-runs are delete-and-reinsert
    idempotent (see `analyze.persist`).
    """
    if dry_run:
        return run_id, AnalyzeResult(run_id=run_id)
    factory = judge_client_factory or _default_judge_factory
    result = await run_analyze_for_run(
        run_id=run_id,
        judge_sample_rate=judge_sample_rate,
        judge_client_factory=factory,
        session_factory=get_session,
    )
    return run_id, result


def _default_judge_factory() -> JudgeClient:
    """Build the configured judge client lazily (only when judging is needed).

    Reads `settings.analyze.judge_model` and looks it up in
    `config/models.yaml` (or `models.dev.yaml` in dev). Raises if the configured
    judge model isn't present in the models config — that's an actionable
    operator error, not something to silently degrade past.
    """
    judge_model_id = settings.analyze.judge_model
    models_cfg = load_models_config()
    spec = models_cfg.get(judge_model_id)
    if spec is None:
        raise ValueError(
            f"settings.analyze.judge_model = {judge_model_id!r} not present in "
            "config/models.yaml; add it or override --judge-model."
        )
    return JudgeClient(model_id=judge_model_id, spec=spec)


__all__ = [
    "resume_run",
    "run_analyze",
    "run_audit",
    "run_crawl",
    "run_simulate",
]
