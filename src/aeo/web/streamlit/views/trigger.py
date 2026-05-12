"""Run Pipeline page: three trigger cards (crawl / audit / simulate).

Each card spawns the relevant async driver in a background daemon thread
and polls the structlog tail file for progress. The run_id is mirrored
to `st.query_params` so a browser refresh re-attaches to the in-flight
run.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import streamlit as st

from aeo.crawl.fetch import ProductionFetcher
from aeo.orchestrate.driver import run_audit, run_crawl, run_simulate
from aeo.simulate.models_config import load_models_config
from aeo.web.streamlit.cost import estimate_simulate_cost
from aeo.web.streamlit.progress import LogTailParser, Phase, ProgressEvent
from aeo.web.streamlit.runtime import todays_log_path
from aeo.web.streamlit.worker import WorkerResult, run_in_worker_thread


def render() -> None:
    st.header("Run Pipeline")
    st.caption(
        "Each card spawns a background thread. Refresh-safe via "
        "`?run_id=...` in the URL. Watch the structured log for progress."
    )
    _crawl_card()
    st.divider()
    _audit_card()
    st.divider()
    _simulate_card()
    st.divider()
    _active_progress()


def _crawl_card() -> None:
    st.subheader("Crawl")
    with st.form("crawl_form"):
        url = st.text_input("URL", placeholder="https://example.com", key="crawl_url")
        col_v, col_c, col_s = st.columns(3)
        vertical = col_v.text_input("Vertical", value="plumbing", key="crawl_vertical")
        city = col_c.text_input("City", value="Austin", key="crawl_city")
        state = col_s.text_input("State", value="TX", key="crawl_state")
        submitted = st.form_submit_button("Run crawl")

    if submitted:
        if not url:
            st.error("URL is required.")
            return
        st.caption("Projected cost: $0.00 (crawl only; no LLM calls).")

        async def _coro() -> Any:
            return await run_crawl(
                url=url,
                vertical=vertical,
                city=city,
                state=state or None,
                fetcher=ProductionFetcher.default(),
            )

        _spawn("crawl", _coro)


def _audit_card() -> None:
    st.subheader("Audit (crawl + audit DAG)")
    with st.form("audit_form"):
        url = st.text_input("URL", placeholder="https://example.com", key="audit_url")
        col_v, col_c, col_s = st.columns(3)
        vertical = col_v.text_input("Vertical", value="plumbing", key="audit_vertical")
        city = col_c.text_input("City", value="Austin", key="audit_city")
        state = col_s.text_input("State", value="TX", key="audit_state")
        submitted = st.form_submit_button("Run audit")

    if submitted:
        if not url:
            st.error("URL is required.")
            return
        st.caption("Projected cost: $0.00 (audit pipeline does no LLM calls).")

        async def _coro() -> Any:
            return await run_audit(
                url=url,
                vertical=vertical,
                city=city,
                state=state or None,
                fetcher=ProductionFetcher.default(),
            )

        _spawn("audit", _coro)


def _simulate_card() -> None:
    st.subheader("Simulate")
    try:
        models_cfg = load_models_config()
    except Exception as exc:  # noqa: BLE001 — surface config errors in the UI
        st.error(f"Could not load models config: {exc}")
        return

    model_ids = list(models_cfg.keys())
    with st.form("simulate_form"):
        domain = st.text_input(
            "Existing domain (skip crawl)",
            placeholder="example.com",
            key="sim_domain",
            help="Leave blank to crawl+audit a fresh URL first.",
        )
        url = st.text_input(
            "URL (fresh full DAG)",
            placeholder="https://example.com",
            key="sim_url",
            help="Used only when 'Existing domain' is empty.",
        )
        col_v, col_c, col_s = st.columns(3)
        vertical = col_v.text_input("Vertical", value="plumbing", key="sim_vertical")
        city = col_c.text_input("City", value="Austin", key="sim_city")
        state = col_s.text_input("State", value="TX", key="sim_state")
        selected_models = st.multiselect(
            "Models",
            options=model_ids,
            default=model_ids[: min(2, len(model_ids))] if model_ids else [],
            key="sim_models",
        )
        preview = st.form_submit_button("Preview cost (dry run)")
        run_now = st.form_submit_button("Run simulate")

    if not preview and not run_now:
        return

    if not domain and not url:
        st.error("Either an existing domain or a URL is required.")
        return
    if domain and url:
        st.error("Provide exactly one of domain OR url — not both.")
        return
    if not selected_models:
        st.error("Pick at least one model.")
        return

    chosen_specs = {mid: models_cfg[mid] for mid in selected_models}

    if preview:
        # Quick local projection without invoking the driver. Defaults match
        # estimate_simple's avg token counts.
        rough = estimate_simulate_cost(query_count=20, model_specs=chosen_specs)
        st.info(
            f"~20 queries × {len(chosen_specs)} models ≈ "
            f"${rough.total_usd:.4f} total. Run with `dry_run=True` for an "
            f"exact pre-flight from the actual query bank."
        )
        st.dataframe(
            [{"model": mid, "projected_usd": float(cost)} for mid, cost in rough.per_model.items()],
            use_container_width=True,
            hide_index=True,
        )
        return

    async def _coro() -> Any:
        return await run_simulate(
            url=url or None,
            domain=domain or None,
            vertical=vertical,
            city=city or "unknown",
            state=state or None,
            models=list(selected_models),
            fetcher=ProductionFetcher.default() if url else None,
            yes=True,  # UI users have already opted in by clicking Run
        )

    _spawn("simulate", _coro)


def _spawn(kind: str, coro_factory: Callable[[], Awaitable[Any]]) -> None:
    """Hand a coro factory to a background thread and remember the run_id."""
    run_id = uuid.uuid4().hex
    st.query_params["run_id"] = run_id
    st.query_params["kind"] = kind
    results: dict[str, WorkerResult] = st.session_state.setdefault("run_results", {})
    run_in_worker_thread(coro_factory=coro_factory, results=results, key=run_id)
    st.success(f"Started {kind} run `{run_id}`. Live progress below.")


def _active_progress() -> None:
    """Render live progress for the most-recent in-flight run, if any."""
    run_id = st.query_params.get("run_id")
    if not run_id:
        return
    results: dict[str, WorkerResult] = st.session_state.get("run_results", {})
    if run_id in results:
        _render_completion(run_id, results[run_id])
        return
    _render_progress_fragment(run_id)


@st.fragment(run_every=1.0)
def _render_progress_fragment(run_id: str) -> None:
    """Tail today's log file every 1s and update the per-phase status."""
    results: dict[str, WorkerResult] = st.session_state.get("run_results", {})
    if run_id in results:
        _render_completion(run_id, results[run_id])
        return

    statuses: dict[Phase, str] = {p: "pending" for p in Phase}
    details: dict[Phase, str] = {p: "" for p in Phase}
    log_path = todays_log_path()
    if log_path.exists():
        parser = LogTailParser(run_id=run_id)
        try:
            with log_path.open(encoding="utf-8") as fh:
                for line in fh:
                    ev: ProgressEvent | None = parser.parse_line(line)
                    if ev is None:
                        continue
                    statuses[ev.phase] = ev.status
                    details[ev.phase] = ev.detail
        except OSError as exc:
            st.caption(f"(log unreadable: {exc})")

    cols = st.columns(len(Phase))
    for col, phase in zip(cols, Phase, strict=True):
        col.metric(phase.value.title(), statuses[phase], delta=details[phase] or None)
    st.caption(f"Live progress for run `{run_id}` — polling {log_path.name}")


def _render_completion(run_id: str, result: WorkerResult) -> None:
    if result.error is not None:
        st.error(f"Run `{run_id}` failed: {result.error}")
        return
    st.success(f"Run `{run_id}` completed.")
    if st.button("Open detail →", key=f"open_{run_id}"):
        st.query_params["run_id"] = run_id
        st.query_params["page"] = "runs"
        st.rerun()


__all__ = ["render"]
