"""Resume page: pick up any interrupted run that has a checkpoint on disk."""

from __future__ import annotations

from typing import Any

import streamlit as st
from sqlalchemy.orm import joinedload

from aeo.crawl.fetch import ProductionFetcher
from aeo.orchestrate.checkpoints import checkpoint_path_for
from aeo.orchestrate.driver import resume_run
from aeo.persist.db import get_session
from aeo.persist.models import AuditRow, CrawlRow, RunRow
from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.format import fmt_run_id
from aeo.web.streamlit.worker import WorkerResult, run_in_worker_thread


def render() -> None:
    st.header(_copy.RESUME_TITLE)
    st.caption(_copy.RESUME_INTRO)
    rows = _list_resumable()
    if not rows:
        st.info(_copy.RESUME_EMPTY)
        return

    for r in rows:
        cols = st.columns([3, 1.5, 1.5, 1.5, 1.5])
        cols[0].markdown(
            f"**{r['domain']}**  \n"
            f"<span style='color:gray;'>run `{fmt_run_id(r['run_id'])}`</span>",
            unsafe_allow_html=True,
        )
        cols[1].write(
            r["started_at"].strftime("%Y-%m-%d %H:%M") if r["started_at"] else "—"
        )
        cols[2].write(r["vertical"] or "—")
        cols[3].write(f"Last: **{r['last_phase']}**")
        if cols[4].button(
            _copy.RESUME_BUTTON_TEMPLATE.format(phase=r["last_phase"]),
            key=f"resume_{r['run_id']}",
        ):
            _start_resume(r["run_id"])


def _list_resumable() -> list[dict[str, Any]]:
    with get_session() as session:
        # Outer-join audits → keep rows that have no audit; filter to those
        # whose checkpoint sqlite still exists on disk.
        runs = (
            session.query(RunRow)
            .outerjoin(AuditRow, AuditRow.run_id == RunRow.id)
            .options(joinedload(RunRow.business))
            .filter(AuditRow.id.is_(None))
            .order_by(RunRow.started_at.desc())
            .limit(50)
            .all()
        )
        out: list[dict[str, Any]] = []
        for run in runs:
            cp = checkpoint_path_for(run.id)
            if not cp.exists():
                continue
            crawl = (
                session.query(CrawlRow).filter(CrawlRow.run_id == run.id).first()
            )
            last_phase = "Crawl" if crawl is not None else "Pending"
            out.append(
                {
                    "run_id": run.id,
                    "domain": run.business.domain,
                    "vertical": run.business.vertical,
                    "started_at": run.started_at,
                    "checkpoint_path": cp,
                    "last_phase": last_phase,
                }
            )
        return out


def _start_resume(run_id: str) -> None:
    async def _coro() -> Any:
        return await resume_run(run_id=run_id, fetcher=ProductionFetcher.default())

    results: dict[str, WorkerResult] = st.session_state.setdefault("run_results", {})
    run_in_worker_thread(coro_factory=_coro, results=results, key=run_id)
    st.query_params["run_id"] = run_id
    st.query_params["kind"] = "resume"
    st.success(
        f"Resuming run `{fmt_run_id(run_id)}` — switch to **Advanced Trigger** "
        "to watch progress."
    )


__all__ = ["render"]
