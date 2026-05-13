"""Demo a Prospect URL — guided stepper page.

Walks one URL through Crawl → Audit → Simulate → Analyze with cost-gated
decisions between phases. Three commit points (audit / simulate / analyze)
wrap four visualized phases on the stepper.

State model (``DemoSession`` in ``st.session_state["demo"]``):

- ``phase1_form`` — initial entry, collect URL/vertical/city/state
- ``phase1_running`` — audit running in worker thread
- ``phase2_form`` — audit results + simulate setup form
- ``phase2_running`` — simulate running
- ``phase3_form`` — simulate results + analyze setup form
- ``phase3_running`` — analyze running
- ``complete`` — all done; analyze results visible
- ``failed`` — a step errored; user can retry

The page rides on today's CLI behavior with no backend changes — two
run_ids per demo session (one from ``run_audit`` Step 1, one from
``run_simulate`` Steps 2-3) are bundled via session state.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import streamlit as st
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import joinedload

from aeo.crawl.fetch import ProductionFetcher
from aeo.observe.costs import aggregate_run_cost
from aeo.orchestrate.driver import run_analyze, run_audit, run_simulate
from aeo.persist.db import get_session
from aeo.persist.models import (
    AnalysisRow,
    AuditRow,
    CheckResultRow,
    CompetitorMentionRow,
    CrawlRow,
    HallucinationRow,
    RunRow,
    SimulationRow,
)
from aeo.simulate.models_config import load_models_config
from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.components import stepper
from aeo.web.streamlit.components.stepper import StepState
from aeo.web.streamlit.cost import estimate_simulate_cost
from aeo.web.streamlit.format import (
    fmt_band,
    fmt_cost,
    fmt_cost_tiny,
    fmt_count,
    fmt_duration,
    fmt_run_id,
)
from aeo.web.streamlit.worker import WorkerResult, run_in_worker_thread

# Repo root, four levels up from src/aeo/web/streamlit/views/demo.py
_REPO_ROOT = Path(__file__).resolve().parents[5]
_VERTICAL_DIR = _REPO_ROOT / "config" / "verticals"

DemoStep = Literal[
    "phase1_form",
    "phase1_running",
    "phase2_form",
    "phase2_running",
    "phase3_form",
    "phase3_running",
    "complete",
    "failed",
]


class DemoSession(BaseModel):
    """All cross-cutting state for one demo walkthrough."""

    model_config = ConfigDict(extra="forbid")

    step: DemoStep = "phase1_form"
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    url: str | None = None
    vertical: str | None = None
    city: str | None = None
    state: str | None = None
    run_id_audit: str | None = None
    run_id_sim: str | None = None
    failed_phase: int | None = None
    last_error: str | None = None
    selected_models: list[str] = Field(default_factory=list)
    judge_sample_rate: float = 1.0


def render() -> None:
    """Entry point for the Demo a Prospect URL page."""
    _hydrate_session_from_url_params()
    session = _get_session()
    _advance_state_from_workers(session)

    st.header(_copy.DEMO_PAGE_TITLE)
    st.caption(_copy.DEMO_PAGE_SUBTITLE)
    st.write("")

    states, current_idx = _stepper_state(session)
    stepper.render(
        labels=list(_copy.DEMO_STEP_LABELS),
        states=states,
        current_index=current_idx,
    )
    st.divider()

    if session.step == "phase1_form":
        _render_phase1_form(session)
    elif session.step == "phase1_running":
        _render_phase1_running(session)
    elif session.step == "phase2_form":
        _render_phase1_results(session)
        st.divider()
        _render_phase2_form(session)
    elif session.step == "phase2_running":
        _render_phase1_results(session)
        st.divider()
        _render_phase2_running(session)
    elif session.step == "phase3_form":
        _render_phase2_results(session)
        st.divider()
        _render_phase3_form(session)
    elif session.step == "phase3_running":
        _render_phase2_results(session)
        st.divider()
        _render_phase3_running(session)
    elif session.step == "complete":
        _render_complete(session)
    elif session.step == "failed":
        _render_failed(session)

    _render_footer(session)


# ---------------------------------------------------------------------------
# Stepper state mapping
# ---------------------------------------------------------------------------

def _stepper_state(session: DemoSession) -> tuple[list[StepState], int]:
    """Map session step to (4 phase-dot states, current_index for label highlight)."""
    s = session.step
    if s == "phase1_form":
        return ["pending", "pending", "pending", "pending"], 0
    if s == "phase1_running":
        return ["running", "running", "pending", "pending"], 0
    if s == "phase2_form":
        return ["done", "done", "pending", "pending"], 2
    if s == "phase2_running":
        return ["done", "done", "running", "pending"], 2
    if s == "phase3_form":
        return ["done", "done", "done", "pending"], 3
    if s == "phase3_running":
        return ["done", "done", "done", "running"], 3
    if s == "complete":
        return ["done", "done", "done", "done"], 3
    if s == "failed":
        return _failure_states(session)
    return ["pending", "pending", "pending", "pending"], 0


def _failure_states(session: DemoSession) -> tuple[list[StepState], int]:
    """Compute states when the most recent step failed."""
    phase = session.failed_phase or 1
    if phase == 1:
        return ["failed", "pending", "pending", "pending"], 0
    if phase == 2:
        return ["done", "done", "failed", "pending"], 2
    return ["done", "done", "done", "failed"], 3


# ---------------------------------------------------------------------------
# Phase 1: Crawl + Audit
# ---------------------------------------------------------------------------

def _render_phase1_form(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP1_HEADER)
    st.markdown(f"_{_copy.DEMO_STEP1_SUBTITLE}_")

    verticals = _available_verticals()
    with st.form("demo_phase1_form"):
        url = st.text_input(
            "Prospect URL",
            placeholder="https://prospect-site.com",
            value=session.url or "",
        )
        if verticals:
            default_idx = (
                verticals.index(session.vertical) if session.vertical in verticals else 0
            )
            vertical = st.selectbox(
                "Vertical",
                options=verticals,
                index=default_idx,
                help="Business category — picks the query bank template.",
            )
        else:
            vertical = st.text_input(
                "Vertical",
                value=session.vertical or "plumbing",
                help="No vertical YAMLs found in config/verticals/.",
            )
        col_c, col_s = st.columns(2)
        city = col_c.text_input("City", value=session.city or "", placeholder="Austin")
        state = col_s.text_input(
            "State", value=session.state or "", placeholder="TX", max_chars=2
        )
        submitted = st.form_submit_button(
            _copy.DEMO_STEP1_CTA, type="primary"
        )

    st.caption(_copy.DEMO_STEP1_ESTIMATE)

    if not submitted:
        return

    err = _validate_url(url)
    if err is not None:
        st.error(_copy.render_error(err))
        return
    if not vertical:
        st.error("Vertical is required.")
        return

    session.url = url.strip()
    session.vertical = vertical
    session.city = city.strip() or "unknown"
    session.state = state.strip() or None
    session.step = "phase1_running"
    session.last_error = None
    session.failed_phase = None
    _persist_session(session)
    _spawn_phase1(session)
    st.rerun()


def _spawn_phase1(session: DemoSession) -> None:
    url = session.url
    vertical = session.vertical
    city = session.city or "unknown"
    state = session.state
    if not (url and vertical):
        raise ValueError("session missing phase-1 fields")

    async def _coro() -> Any:
        return await run_audit(
            url=url,
            vertical=vertical,
            city=city,
            state=state,
            fetcher=ProductionFetcher.default(),
        )

    run_in_worker_thread(
        coro_factory=_coro, results=_worker_results(), key="demo:phase1"
    )


@st.fragment(run_every=1.5)
def _render_phase1_running(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP1_HEADER)
    st.info("Crawling and auditing the site — typically takes 30-60s.")
    if "demo:phase1" in _worker_results():
        # Worker completed; the parent script will re-run and pick it up.
        st.rerun()


def _render_phase1_results(session: DemoSession) -> None:
    """Read-only display of Step 1 results (shown above Step 2 form, etc.)."""
    if not session.run_id_audit:
        st.warning("No audit run on disk.")
        return
    with get_session() as ses:
        run = (
            ses.query(RunRow)
            .options(joinedload(RunRow.business))
            .filter_by(id=session.run_id_audit)
            .one_or_none()
        )
        if run is None:
            st.error(_copy.render_error("run_not_found"))
            return
        crawl = ses.query(CrawlRow).filter_by(run_id=session.run_id_audit).one_or_none()
        audit = ses.query(AuditRow).filter_by(run_id=session.run_id_audit).one_or_none()
        checks: list[CheckResultRow] = (
            ses.query(CheckResultRow).filter_by(audit_id=audit.id).all() if audit else []
        )
        if audit is None or crawl is None:
            st.warning("Audit incomplete — see Run History for partial results.")
            return

        band, color = fmt_band(audit.score_total, audit.score_max)
        st.markdown(
            f"<div style='font-size:42px; font-weight:600;'>"
            f"<span style='color:{color};'>{audit.score_total:.0f}</span>"
            f" / 100 — {band}</div>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"audit completed in "
            f"{fmt_duration(crawl.crawl_duration_ms / 1000)} · "
            f"{fmt_count(crawl.pages_crawled)} pages crawled · {run.business.domain}"
        )

        st.markdown(f"**{_copy.DEMO_STEP1_FINDINGS_HEADER}**")
        ranked = _rank_findings(checks)
        if not ranked:
            st.caption("Site passes every checker.")
        else:
            for f in ranked[:3]:
                lost = f["points_possible"] - f["points_earned"]
                st.markdown(
                    f"- **{f['checker']}** · +{lost:.0f} pts if fixed — {f['hint']}"
                )

        with st.expander(_copy.DEMO_STEP1_ALL_FINDINGS_LABEL):
            st.dataframe(
                [
                    {
                        "Checker": cr.checker_id,
                        "Status": cr.status,
                        "Points": f"{cr.points_earned:.0f}/{cr.points_possible:.0f}",
                        "Findings": fmt_count(len(cr.findings_json or [])),
                    }
                    for cr in checks
                ],
                width="stretch",
                hide_index=True,
            )

        with st.expander(_copy.DEMO_STEP1_CRAWL_SUMMARY_LABEL):
            col_a, col_b, col_c = st.columns(3)
            col_a.metric("Pages crawled", fmt_count(crawl.pages_crawled))
            col_b.metric("Duration", fmt_duration(crawl.crawl_duration_ms / 1000))
            meta = crawl.metadata_json or {}
            col_c.metric("Pages attempted", str(meta.get("pages_attempted", "—")))
            if meta.get("antibot_block"):
                st.warning(
                    f"Antibot signal detected: {meta['antibot_block']}. "
                    "Some pages may be missing."
                )

        meta = crawl.metadata_json or {}
        if "business_facts" in meta:
            with st.expander(_copy.DEMO_STEP1_BUSINESS_FACTS_LABEL):
                st.json(meta["business_facts"])


# ---------------------------------------------------------------------------
# Phase 2: Simulate
# ---------------------------------------------------------------------------

def _render_phase2_form(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP2_HEADER)
    st.markdown(f"_{_copy.DEMO_STEP2_SUBTITLE}_")

    try:
        models_cfg = load_models_config()
    except FileNotFoundError:
        st.error(_copy.render_error("models_config_missing"))
        return
    except Exception as exc:  # noqa: BLE001 — surface to UI
        st.error(
            f"**{_copy.ERRORS['models_config_invalid']['happened']}**  \n"
            f"{exc}.  \n{_copy.ERRORS['models_config_invalid']['to_do']}"
        )
        return

    model_ids = list(models_cfg.keys())
    default = session.selected_models or model_ids
    selected = st.multiselect(
        "Models",
        options=model_ids,
        default=default,
        help="Each model adds one full pass of the query bank.",
    )
    session.selected_models = selected

    if not selected:
        st.warning(_copy.render_error("no_models_selected"))
        return

    chosen_specs = {mid: models_cfg[mid] for mid in selected}
    estimate = estimate_simulate_cost(query_count=20, model_specs=chosen_specs)
    st.metric(
        "Projected cost",
        fmt_cost(estimate.total_usd),
        delta=f"~20 queries x {len(chosen_specs)} models",
        delta_color="off",
    )

    col_a, col_b = st.columns([3, 2])
    run_now = col_a.button(
        _copy.DEMO_STEP2_CTA_TEMPLATE.format(cost=fmt_cost(estimate.total_usd)),
        type="primary",
        key="phase2_run",
    )
    preview = col_b.button(_copy.DEMO_STEP2_PREVIEW_CTA, key="phase2_preview")

    if preview:
        st.markdown("**Per-model preview**")
        st.dataframe(
            [
                {"Model": mid, "Projected cost": fmt_cost_tiny(cost)}
                for mid, cost in estimate.per_model.items()
            ],
            width="stretch",
            hide_index=True,
        )

    if run_now:
        session.step = "phase2_running"
        _persist_session(session)
        _spawn_phase2(session)
        st.rerun()


def _spawn_phase2(session: DemoSession) -> None:
    url = session.url
    vertical = session.vertical
    city = session.city or "unknown"
    state = session.state
    models = list(session.selected_models)
    if not (url and vertical and models):
        raise ValueError("session missing phase-2 fields")
    domain = urlparse(url).netloc or url

    async def _coro() -> Any:
        return await run_simulate(
            domain=domain,
            vertical=vertical,
            city=city,
            state=state,
            models=models,
            yes=True,
        )

    run_in_worker_thread(
        coro_factory=_coro, results=_worker_results(), key="demo:phase2"
    )


@st.fragment(run_every=2.0)
def _render_phase2_running(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP2_HEADER)
    st.info("Running LLM simulations — typically 1-3 minutes.")
    if "demo:phase2" in _worker_results():
        st.rerun()


def _render_phase2_results(session: DemoSession) -> None:
    if not session.run_id_sim:
        st.warning("No simulate run on disk yet.")
        return
    with get_session() as ses:
        sims: list[SimulationRow] = (
            ses.query(SimulationRow)
            .filter_by(run_id=session.run_id_sim)
            .order_by(SimulationRow.run_at.asc())
            .all()
        )
        if not sims:
            st.warning("No simulations on disk — the run may have failed silently.")
            return

        n = len(sims)
        total_cost = sum((s.cost_usd for s in sims), Decimal("0"))
        grounded = sum(1 for s in sims if s.grounded)
        avg_latency = sum(s.latency_ms for s in sims) / n
        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("Total queries", fmt_count(n))
        col_b.metric("Total cost", fmt_cost(total_cost))
        col_c.metric("Grounded %", f"{(grounded / n * 100):.0f}%")
        col_d.metric("Avg latency", fmt_duration(avg_latency / 1000))

        st.markdown(f"**{_copy.DEMO_STEP2_PER_MODEL_HEADER}**")
        st.dataframe(_aggregate_per_model(sims), width="stretch", hide_index=True)

        with st.expander(_copy.DEMO_STEP2_SAMPLE_INSPECTOR_LABEL):
            idx = st.number_input(
                "Row",
                min_value=0,
                max_value=len(sims) - 1,
                value=0,
                step=1,
                key="demo_sim_idx",
            )
            chosen = sims[int(idx)]
            st.markdown(f"**Query**: {chosen.query}")
            st.markdown(f"**Model**: `{chosen.model_id}` ({chosen.provider})")
            st.markdown(
                f"**Cost**: {fmt_cost_tiny(chosen.cost_usd)} · "
                f"**Latency**: {fmt_duration(chosen.latency_ms / 1000)} · "
                f"**Tokens**: {fmt_count(chosen.input_tokens)} in / "
                f"{fmt_count(chosen.output_tokens)} out"
            )
            st.markdown("---")
            st.markdown(chosen.response_text)
            if chosen.citations_json:
                st.markdown("**Citations**")
                st.dataframe(chosen.citations_json, width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Phase 3: Analyze
# ---------------------------------------------------------------------------

def _render_phase3_form(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP3_HEADER)
    st.markdown(f"_{_copy.DEMO_STEP3_SUBTITLE}_")

    sample_rate = st.slider(
        _copy.DEMO_STEP3_SLIDER_LABEL,
        min_value=0.05,
        max_value=1.0,
        value=session.judge_sample_rate,
        step=0.05,
        help=_copy.DEMO_STEP3_SLIDER_HELP,
    )
    session.judge_sample_rate = sample_rate

    sim_count = _count_simulations(session.run_id_sim or "")
    if sim_count == 0:
        st.error(_copy.render_error("no_simulations_for_run"))
        return

    judge_estimate = _project_judge_cost(sim_count, sample_rate)
    st.metric(
        "Projected cost",
        fmt_cost(judge_estimate),
        delta=f"~{int(sim_count * sample_rate)} judge calls",
        delta_color="off",
    )

    if st.button(
        _copy.DEMO_STEP3_CTA_TEMPLATE.format(cost=fmt_cost(judge_estimate)),
        type="primary",
        key="phase3_run",
    ):
        session.step = "phase3_running"
        _persist_session(session)
        _spawn_phase3(session)
        st.rerun()


def _spawn_phase3(session: DemoSession) -> None:
    sim_run_id = session.run_id_sim
    rate = session.judge_sample_rate
    if not sim_run_id:
        raise ValueError("session missing run_id_sim")

    async def _coro() -> Any:
        return await run_analyze(run_id=sim_run_id, judge_sample_rate=rate)

    run_in_worker_thread(
        coro_factory=_coro, results=_worker_results(), key="demo:phase3"
    )


@st.fragment(run_every=2.0)
def _render_phase3_running(session: DemoSession) -> None:
    st.subheader(_copy.DEMO_STEP3_HEADER)
    st.info("LLM-as-judge is scoring each simulation — usually under a minute.")
    if "demo:phase3" in _worker_results():
        st.rerun()


def _render_complete(session: DemoSession) -> None:
    """Final state — show analyze results + completion banner."""
    if not session.run_id_sim:
        st.warning("No simulate run found.")
        return

    with get_session() as ses:
        sims: list[SimulationRow] = (
            ses.query(SimulationRow).filter_by(run_id=session.run_id_sim).all()
        )
        sim_ids = [s.id for s in sims]
        analyses: list[AnalysisRow] = (
            ses.query(AnalysisRow).filter(AnalysisRow.simulation_id.in_(sim_ids)).all()
            if sim_ids
            else []
        )
        if not analyses:
            st.warning("No analyses on disk — the run may have failed silently.")
            return
        analysis_ids = [a.id for a in analyses]
        competitors: list[CompetitorMentionRow] = (
            ses.query(CompetitorMentionRow)
            .filter(CompetitorMentionRow.analysis_id.in_(analysis_ids))
            .all()
            if analysis_ids
            else []
        )
        hallucinations: list[HallucinationRow] = (
            ses.query(HallucinationRow)
            .filter(HallucinationRow.analysis_id.in_(analysis_ids))
            .all()
            if analysis_ids
            else []
        )

        st.subheader(_copy.DEMO_STEP3_HEADER + " — results")

        appeared = sum(1 for a in analyses if a.appeared)
        n = len(analyses)
        appeared_ranks = [a.rank for a in analyses if a.appeared and a.rank is not None]
        avg_rank = sum(appeared_ranks) / len(appeared_ranks) if appeared_ranks else None
        total_judge_cost = sum((a.judge_cost_usd for a in analyses), Decimal("0"))

        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("Appeared", f"{(appeared / n * 100):.0f}%")
        col_b.metric("Avg rank", f"{avg_rank:.1f}" if avg_rank else "—")
        col_c.metric("Hallucinations", fmt_count(len(hallucinations)))
        col_d.metric("Judge cost", fmt_cost(total_judge_cost))

        citation_counts: Counter[str] = Counter(a.citation_type for a in analyses)
        st.markdown("**Citation types**")
        st.dataframe(
            [
                {"Type": ct, "Count": fmt_count(cnt)}
                for ct, cnt in citation_counts.most_common()
            ],
            width="stretch",
            hide_index=True,
        )

        if competitors:
            comp_counts: Counter[str] = Counter(c.competitor_name for c in competitors)
            st.markdown("**Top competitors mentioned**")
            st.dataframe(
                [
                    {"Competitor": name, "Mentions": fmt_count(count)}
                    for name, count in comp_counts.most_common(10)
                ],
                width="stretch",
                hide_index=True,
            )

        st.markdown("**Hallucinations (LLM claim vs. ground truth)**")
        if hallucinations:
            st.dataframe(
                [
                    {
                        "Type": h.claim_type,
                        "LLM said": h.llm_claim,
                        "Ground truth": h.ground_truth,
                        "Severity": h.severity,
                    }
                    for h in hallucinations
                ],
                width="stretch",
                hide_index=True,
            )
        else:
            st.success(_copy.DEMO_STEP3_NO_HALLUCINATIONS)

    st.divider()
    total = _fetch_total_cost(session.run_id_audit, session.run_id_sim)
    st.success(_copy.DEMO_STEP3_DONE_BANNER_TEMPLATE.format(cost=fmt_cost(total)))
    col_a, col_b = st.columns([2, 2])
    if col_a.button(_copy.DEMO_STEP3_OPEN_HISTORY_CTA, type="primary", key="done_history"):
        st.query_params["page"] = "runs"
        st.query_params["run_id"] = session.run_id_sim
        st.rerun()
    if col_b.button(_copy.DEMO_STEP3_NEW_DEMO_CTA, key="done_new"):
        _reset_session()
        st.rerun()


# ---------------------------------------------------------------------------
# Failed state
# ---------------------------------------------------------------------------

def _render_failed(session: DemoSession) -> None:
    st.error("**The most recent step failed.**")
    if session.last_error:
        st.code(session.last_error, language="text")
    st.write("")

    phase = session.failed_phase or 1
    can_retry = _can_retry(session, phase)

    col_a, col_b = st.columns([2, 2])
    if not can_retry:
        col_a.info("Session expired — please start a new demo.")
    elif col_a.button(_copy.DEMO_RETRY_CTA, type="primary", key="failed_retry"):
        if phase == 1:
            session.step = "phase1_running"
            _persist_session(session)
            _spawn_phase1(session)
        elif phase == 2:
            session.step = "phase2_running"
            _persist_session(session)
            _spawn_phase2(session)
        else:
            session.step = "phase3_running"
            _persist_session(session)
            _spawn_phase3(session)
        st.rerun()
    if col_b.button(_copy.DEMO_NEW_DEMO_TERTIARY_CTA, key="failed_new"):
        _reset_session()
        st.rerun()


def _can_retry(session: DemoSession, phase: int) -> bool:
    """All phases need url+vertical; later phases also need the prior run_id."""
    if not (session.url and session.vertical):
        return False
    if phase >= 2 and not session.run_id_audit:
        return False
    if phase >= 3 and not session.run_id_sim:
        return False
    return True


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

def _render_footer(session: DemoSession) -> None:
    if session.step == "phase1_form":
        return
    st.divider()
    elapsed = (datetime.now(UTC) - session.started_at).total_seconds()
    spent = _fetch_total_cost(session.run_id_audit, session.run_id_sim)
    st.caption(
        _copy.DEMO_FOOTER_SESSION_TEMPLATE.format(
            started_at=session.started_at.strftime("%H:%M UTC"),
            elapsed=fmt_duration(elapsed),
            cost=fmt_cost(spent),
        )
    )
    bits: list[str] = []
    if session.run_id_audit:
        bits.append(f"audit `{fmt_run_id(session.run_id_audit)}`")
    if session.run_id_sim:
        bits.append(f"sim `{fmt_run_id(session.run_id_sim)}`")
    if bits:
        st.caption(" · ".join(bits))


# ---------------------------------------------------------------------------
# Session / state
# ---------------------------------------------------------------------------

def _get_session() -> DemoSession:
    raw = st.session_state.get("demo")
    if isinstance(raw, DemoSession):
        return raw
    if isinstance(raw, dict):
        try:
            sess = DemoSession.model_validate(raw)
            st.session_state["demo"] = sess
            return sess
        except Exception:  # noqa: BLE001 — fall through to a fresh session
            pass
    session = DemoSession()
    st.session_state["demo"] = session
    return session


_QUERY_PARAM_FIELDS: tuple[tuple[str, str], ...] = (
    ("run_audit", "run_id_audit"),
    ("run_sim", "run_id_sim"),
    ("url", "url"),
    ("vertical", "vertical"),
    ("city", "city"),
    ("state", "state"),
)


def _persist_session(session: DemoSession) -> None:
    st.session_state["demo"] = session
    st.query_params["page"] = "demo"
    st.query_params["step"] = session.step
    for param_key, field_name in _QUERY_PARAM_FIELDS:
        value = getattr(session, field_name)
        if value:
            st.query_params[param_key] = value
        else:
            st.query_params.pop(param_key, None)


def _hydrate_session_from_url_params() -> None:
    if "demo" in st.session_state:
        return
    step = st.query_params.get("step")
    params = {
        field_name: st.query_params.get(param_key)
        for param_key, field_name in _QUERY_PARAM_FIELDS
    }
    if not (step or any(params.values())):
        return
    # Validate URL before trusting it — drop if malformed.
    if params.get("url") and _validate_url(params["url"]) is not None:
        params["url"] = None
    valid_steps = {
        "phase1_form",
        "phase1_running",
        "phase2_form",
        "phase2_running",
        "phase3_form",
        "phase3_running",
        "complete",
        "failed",
    }
    st.session_state["demo"] = DemoSession(
        step=step if step in valid_steps else "phase1_form",  # type: ignore[arg-type]
        **{k: v for k, v in params.items() if v is not None},
    )


def _reset_session() -> None:
    st.session_state.pop("demo", None)
    st.session_state.pop("demo_worker_results", None)
    for key in ("step", *(param_key for param_key, _ in _QUERY_PARAM_FIELDS)):
        st.query_params.pop(key, None)


def _worker_results() -> dict[str, WorkerResult]:
    results: dict[str, WorkerResult] = st.session_state.setdefault(
        "demo_worker_results", {}
    )
    return results


def _advance_state_from_workers(session: DemoSession) -> None:
    """Check worker results and advance ``session.step`` accordingly."""
    results = _worker_results()
    step_map = {
        "phase1_running": ("demo:phase1", 1),
        "phase2_running": ("demo:phase2", 2),
        "phase3_running": ("demo:phase3", 3),
    }
    entry = step_map.get(session.step)
    if entry is None:
        return
    key, phase = entry
    result = results.get(key)
    if result is None:
        return
    if result.error is not None:
        session.step = "failed"
        session.failed_phase = phase
        session.last_error = result.error
        _persist_session(session)
        results.pop(key, None)
        return

    # Success — extract the run_id from the (run_id, _) tuple driver result.
    if phase == 1:
        run_id, _audit_result = result.value
        session.run_id_audit = run_id
        session.step = "phase2_form"
    elif phase == 2:
        run_id, _sim_result = result.value
        session.run_id_sim = run_id
        session.step = "phase3_form"
    else:
        session.step = "complete"
    _persist_session(session)
    results.pop(key, None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _validate_url(url: str) -> str | None:
    if not url or not url.strip():
        return "url_required"
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return "url_malformed"
    return None


def _available_verticals() -> list[str]:
    if not _VERTICAL_DIR.exists():
        return []
    return sorted(p.stem for p in _VERTICAL_DIR.glob("*.yaml"))


def _count_simulations(run_id: str) -> int:
    if not run_id:
        return 0
    with get_session() as ses:
        return ses.query(SimulationRow).filter_by(run_id=run_id).count()


def _project_judge_cost(sim_count: int, sample_rate: float) -> Decimal:
    """Cheap heuristic — assume judge cost ~$0.002 per call.

    The Models & Pricing page has the real calculator; here we just want a
    visible estimate. Refined inside the analyze runner pre-flight.
    """
    return Decimal(str(round(sim_count * sample_rate * 0.002, 4)))


def _rank_findings(checks: list[CheckResultRow]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for cr in checks:
        lost = cr.points_possible - cr.points_earned
        if lost <= 0:
            continue
        findings = cr.findings_json or []
        hint = ""
        if findings and isinstance(findings, list):
            first = findings[0]
            if isinstance(first, dict):
                hint = first.get("remediation_hint") or first.get("message") or ""
        rows.append(
            {
                "checker": cr.checker_id,
                "points_earned": cr.points_earned,
                "points_possible": cr.points_possible,
                "hint": hint or f"Improve {cr.checker_id}",
            }
        )
    rows.sort(key=lambda r: r["points_possible"] - r["points_earned"], reverse=True)
    return rows


def _fetch_total_cost(
    run_id_audit: str | None, run_id_sim: str | None
) -> Decimal:
    total = Decimal("0")
    with get_session() as ses:
        if run_id_audit:
            total += aggregate_run_cost(ses, run_id_audit)
        if run_id_sim:
            total += aggregate_run_cost(ses, run_id_sim)
    return total


def _aggregate_per_model(sims: list[SimulationRow]) -> list[dict[str, Any]]:
    grouped: dict[str, list[SimulationRow]] = defaultdict(list)
    for s in sims:
        grouped[s.model_id].append(s)
    rows: list[dict[str, Any]] = []
    for model_id, group in grouped.items():
        n = len(group)
        cost = sum((s.cost_usd for s in group), Decimal("0"))
        grounded = sum(1 for s in group if s.grounded)
        citations = sum(len(s.citations_json or []) for s in group)
        avg_latency = sum(s.latency_ms for s in group) / n
        rows.append(
            {
                "Model": model_id,
                "Queries": fmt_count(n),
                "Cost": fmt_cost(cost),
                "Grounded %": f"{(grounded / n * 100):.0f}%",
                "Citations": fmt_count(citations),
                "Avg latency": fmt_duration(avg_latency / 1000),
            }
        )
    return rows


__all__ = ["DemoSession", "render"]
