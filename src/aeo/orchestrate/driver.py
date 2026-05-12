"""High-level drivers used by the CLI.

Per PRD §15 invariant 1: `cli.py` only parses args and calls into here.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from langchain_core.runnables import RunnableConfig
from sqlalchemy.orm import Session

from aeo.audit.persist import persist_audit
from aeo.crawl.ingest import Fetcher
from aeo.crawl.snapshot import persist_crawl
from aeo.observe.logging import bind_run_id, get_logger
from aeo.orchestrate.checkpoints import checkpoint_path_for, thread_config
from aeo.orchestrate.workflow import build_graph
from aeo.persist.db import get_session
from aeo.persist.models import BusinessRow, RunRow
from aeo.types.audit import AuditResult
from aeo.types.business import BusinessProfile, Location
from aeo.types.crawl import CrawlResult
from aeo.types.workflow import WorkflowState

log = get_logger(__name__)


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


__all__ = ["resume_run", "run_audit", "run_crawl"]
