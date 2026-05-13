"""Advanced Trigger page: per-phase trigger cards for power users.

Each card spawns the relevant async driver in a background daemon thread
and polls the structlog tail file for progress. The run_id is mirrored
to ``st.query_params`` so a browser refresh re-attaches to the in-flight
run.

New users should prefer the **Demo a Prospect URL** page — it walks the
full pipeline with cost-gated commit points and guidance copy at every
step. This page is for re-triggering a single phase or working on an
existing run.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from typing import Any

import streamlit as st

from aeo.config import settings
from aeo.crawl.fetch import ProductionFetcher
from aeo.orchestrate.driver import run_analyze, run_audit, run_crawl, run_simulate
from aeo.persist.db import get_session
from aeo.persist.models import SimulationRow
from aeo.simulate.models_config import ModelSpec, load_models_config
from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.cost import estimate_analyze_cost, estimate_simulate_cost
from aeo.web.streamlit.format import fmt_cost, fmt_cost_tiny
from aeo.web.streamlit.progress import LogTailParser, Phase, ProgressEvent
from aeo.web.streamlit.runtime import todays_log_path
from aeo.web.streamlit.worker import WorkerResult, run_in_worker_thread


def render() -> None:
    st.header(_copy.TRIGGER_TITLE)
    st.caption(_copy.TRIGGER_INTRO)
    _active_progress()
    _crawl_card()
    st.divider()
    _audit_card()
    st.divider()
    _simulate_card()
    st.divider()
    _analyze_card()


def _cheapest_model_id(specs: dict[str, ModelSpec]) -> str | None:
    """Cheapest model by combined input+output cost per million tokens."""
    if not specs:
        return None
    return min(
        specs,
        key=lambda mid: specs[mid].cost_input_per_mtok + specs[mid].cost_output_per_mtok,
    )


def _crawl_card() -> None:
    st.subheader(_copy.TRIGGER_CRAWL_SUBHEADER)
    st.caption(
        "Fetch one URL — both no-JS and full-render — and persist a page "
        "inventory snapshot. No audit, no LLM calls."
    )
    with st.form("crawl_form"):
        url = st.text_input("URL", placeholder="https://example.com", key="crawl_url")
        col_v, col_c, col_s = st.columns(3)
        vertical = col_v.text_input("Vertical", value="plumbing", key="crawl_vertical")
        city = col_c.text_input("City", value="Austin", key="crawl_city")
        state = col_s.text_input("State", value="TX", key="crawl_state")
        submitted = st.form_submit_button("Run crawl")

    if submitted:
        if not url:
            st.error(_copy.render_error("url_required"))
            return
        st.caption(_copy.TRIGGER_CRAWL_COST)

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
    st.subheader(_copy.TRIGGER_AUDIT_SUBHEADER)
    st.caption(
        "Crawl + run the 15-checker rubric (10 core + 5 agent-readiness). Same as "
        "Step 1 of the Demo page, exposed here for re-runs."
    )
    with st.form("audit_form"):
        url = st.text_input("URL", placeholder="https://example.com", key="audit_url")
        col_v, col_c, col_s = st.columns(3)
        vertical = col_v.text_input("Vertical", value="plumbing", key="audit_vertical")
        city = col_c.text_input("City", value="Austin", key="audit_city")
        state = col_s.text_input("State", value="TX", key="audit_state")
        submitted = st.form_submit_button("Run audit")

    if submitted:
        if not url:
            st.error(_copy.render_error("url_required"))
            return
        st.caption(_copy.TRIGGER_AUDIT_COST)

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
    st.subheader(_copy.TRIGGER_SIMULATE_SUBHEADER)
    st.caption(
        "Render the query bank against the selected models. Provide either "
        "an existing domain (skips crawl+audit) or a fresh URL (runs the "
        "full DAG)."
    )
    try:
        models_cfg = load_models_config()
    except FileNotFoundError:
        st.error(_copy.render_error("models_config_missing"))
        return
    except Exception as exc:  # noqa: BLE001 — surface config errors in the UI
        st.error(
            f"**{_copy.ERRORS['models_config_invalid']['happened']}**  \n"
            f"{exc}.  \n{_copy.ERRORS['models_config_invalid']['to_do']}"
        )
        return

    model_ids = list(models_cfg.keys())
    cheapest = _cheapest_model_id(models_cfg)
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
            default=[cheapest] if cheapest else [],
            key="sim_models",
            help=(
                "Defaults to the cheapest configured model. Each extra model "
                "multiplies cost — preview before running."
            ),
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
        st.error(_copy.render_error("no_models_selected"))
        return

    chosen_specs = {mid: models_cfg[mid] for mid in selected_models}

    if preview:
        # Quick local projection without invoking the driver. Defaults match
        # estimate_simple's avg token counts.
        rough = estimate_simulate_cost(query_count=20, model_specs=chosen_specs)
        st.info(
            f"~20 queries x {len(chosen_specs)} models = "
            f"**{fmt_cost(rough.total_usd)}** projected. The actual runner's "
            "dry-run mode produces an exact pre-flight from the live query bank."
        )
        st.dataframe(
            [
                {"Model": mid, "Projected cost": fmt_cost_tiny(cost)}
                for mid, cost in rough.per_model.items()
            ],
            width="stretch",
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


def _analyze_card() -> None:
    """Re-judge an existing run's simulations. Cheap (~$0.002/judge)."""
    st.subheader(_copy.TRIGGER_ANALYZE_SUBHEADER)
    st.caption(_copy.TRIGGER_HEURISTIC_NOTE)
    try:
        models_cfg = load_models_config()
    except FileNotFoundError:
        st.error(_copy.render_error("models_config_missing"))
        return
    except Exception as exc:  # noqa: BLE001 — surface config errors
        st.error(
            f"**{_copy.ERRORS['models_config_invalid']['happened']}**  \n"
            f"{exc}.  \n{_copy.ERRORS['models_config_invalid']['to_do']}"
        )
        return
    judge_model_id = settings.analyze.judge_model
    judge_spec = models_cfg.get(judge_model_id)
    if judge_spec is None:
        st.error(
            f"**{_copy.ERRORS['judge_model_missing']['happened']}**  \n"
            f"`{judge_model_id}` isn't configured.  \n"
            f"{_copy.ERRORS['judge_model_missing']['to_do']}"
        )
        return

    prefill = st.query_params.get("prefill_run") or st.query_params.get("run_id") or ""
    with st.form("analyze_form"):
        run_id = st.text_input(
            "run_id",
            value=prefill,
            placeholder="paste a run_id from the All Runs tab",
            key="analyze_run_id",
        )
        sample_rate = st.slider(
            "judge sample rate",
            min_value=0.05,
            max_value=1.0,
            value=1.0,
            step=0.05,
            key="analyze_sample_rate",
            help="Fraction of simulations to send to the LLM judge. Non-sampled "
            "simulations get heuristic-only verdicts (no LLM cost).",
        )
        submitted = st.form_submit_button("Re-judge (run analyze)")

    if not run_id:
        st.caption(
            "Pick a run with existing simulations to estimate cost — the "
            "judge calls one model per sampled simulation."
        )
        return

    sim_count = _count_simulations(run_id)
    if sim_count == 0:
        st.warning(
            f"**{_copy.ERRORS['no_simulations_for_run']['happened']}**  \n"
            f"Run `{run_id}` has no simulations.  \n"
            f"{_copy.ERRORS['no_simulations_for_run']['to_do']}"
        )
        return

    estimate = estimate_analyze_cost(
        simulation_count=sim_count, judge_spec=judge_spec, sample_rate=sample_rate
    )
    st.caption(
        f"~{estimate.query_count} judge call(s) at `{judge_model_id}` → "
        f"projected **{fmt_cost_tiny(estimate.total_usd)}**"
    )

    if not submitted:
        return

    async def _coro() -> Any:
        return await run_analyze(run_id=run_id, judge_sample_rate=sample_rate)

    _spawn("analyze", _coro, run_id_override=run_id)


def _count_simulations(run_id: str) -> int:
    """Cheap count of SimulationRow for a run (UI cost estimate prerequisite)."""
    with get_session() as session:
        return session.query(SimulationRow).filter_by(run_id=run_id).count()


def _spawn(
    kind: str,
    coro_factory: Callable[[], Coroutine[Any, Any, Any]],
    *,
    run_id_override: str | None = None,
) -> None:
    """Hand a coro factory to a background thread and remember the run_id.

    `run_id_override` is used when the kind operates on an *existing* run
    (analyze) rather than minting a new one.
    """
    run_id = run_id_override or uuid.uuid4().hex
    st.query_params["run_id"] = run_id
    st.query_params["kind"] = kind
    results: dict[str, WorkerResult] = st.session_state.setdefault("run_results", {})
    run_in_worker_thread(coro_factory=coro_factory, results=results, key=run_id)
    # Re-render so _active_progress (at the top) picks up the new run_id
    # immediately instead of waiting for the fragment's next 1s tick.
    st.rerun()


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

    statuses: dict[Phase, str] = dict.fromkeys(Phase, "pending")
    details: dict[Phase, str] = dict.fromkeys(Phase, "")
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
