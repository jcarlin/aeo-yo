"""Run History page: list every persisted run + drill-down detail.

Read-only over the SQLite DB. No trigger logic lives here — that belongs
to ``views/trigger.py`` (the Advanced Trigger page) or ``views/demo.py``
(the Demo a Prospect URL stepper). Drill-down splits the run into five
sub-tabs: Crawl / Audit / Simulate / Analyze / Errors.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

import streamlit as st
from sqlalchemy.orm import joinedload

from aeo.persist.db import get_session
from aeo.persist.models import (
    AnalysisRow,
    AuditRow,
    BusinessRow,
    CheckResultRow,
    CompetitorMentionRow,
    CrawlRow,
    HallucinationRow,
    RunRow,
    SimulationRow,
)
from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.format import (
    fmt_band,
    fmt_cost,
    fmt_cost_tiny,
    fmt_count,
    fmt_duration,
    fmt_run_id,
)


def render() -> None:
    """Entry point: list view, plus drill-down for `?run_id=...`."""
    st.header(_copy.RUN_HISTORY_TITLE)
    selected = st.query_params.get("run_id")
    if selected:
        _render_back_link()
        _render_run_detail(selected)
        return
    _render_run_list()


def _render_back_link() -> None:
    if st.button(_copy.RUN_HISTORY_BACK_LABEL, key="back_to_list"):
        st.query_params.pop("run_id", None)
        st.rerun()


def _render_run_list() -> None:
    st.caption(_copy.RUN_HISTORY_INTRO)
    rows = _list_run_summaries()
    if not rows:
        st.info(_copy.RUN_HISTORY_EMPTY)
        return

    with st.expander("Status legend", expanded=False):
        for glyph_label, description in _copy.STATUS_LEGEND.items():
            st.caption(f"**{glyph_label}** — {description}")

    st.caption(f"{fmt_count(len(rows))} run(s)")

    demo_run_ids = _demo_session_run_ids()

    header_cols = st.columns([3, 1, 1.5, 1.2, 1, 1, 1, 1])
    for label, col in zip(_copy.RUN_HISTORY_COLUMN_HEADERS, header_cols, strict=True):
        col.caption(label)
    for r in rows:
        status_glyph = _status_glyph(r)
        score_str = f"{r['score']:.0f}" if r["score"] is not None else "—"
        cost_str = fmt_cost(r["cost_usd"]) if r["cost_usd"] else "—"
        analyzed_str = fmt_count(r["analysis_count"]) if r["analysis_count"] else "—"
        cols = st.columns([3, 1, 1.5, 1.2, 1, 1, 1, 1])
        demo_badge = _copy.RUN_HISTORY_DEMO_BADGE if r["run_id"] in demo_run_ids else ""
        cols[0].markdown(
            f"**{r['domain']}**" + (f"  \n_{demo_badge}_" if demo_badge else "")
        )
        cols[1].write(r["vertical"] or "—")
        cols[2].write(
            r["started_at"].strftime("%Y-%m-%d %H:%M") if r["started_at"] else "—"
        )
        cols[3].write(f"{status_glyph} {r['status']}")
        cols[4].write(score_str)
        cols[5].write(fmt_count(r["sim_count"]))
        cols[6].write(analyzed_str)
        cols[7].write(cost_str)
        if st.button(_copy.RUN_HISTORY_INSPECT_LABEL, key=f"inspect_{r['run_id']}"):
            st.query_params["run_id"] = r["run_id"]
            st.rerun()


def _render_run_detail(run_id: str) -> None:
    with get_session() as session:
        run = (
            session.query(RunRow)
            .options(joinedload(RunRow.business))
            .filter(RunRow.id == run_id)
            .one_or_none()
        )
        if run is None:
            st.error(_copy.render_error("run_not_found"))
            return
        biz = run.business
        crawl = session.query(CrawlRow).filter(CrawlRow.run_id == run_id).one_or_none()
        audit = session.query(AuditRow).filter(AuditRow.run_id == run_id).one_or_none()
        checks: list[CheckResultRow] = (
            session.query(CheckResultRow).filter(CheckResultRow.audit_id == audit.id).all()
            if audit is not None
            else []
        )
        sims: list[SimulationRow] = (
            session.query(SimulationRow)
            .filter(SimulationRow.run_id == run_id)
            .order_by(SimulationRow.run_at.asc())
            .all()
        )
        sim_ids = [s.id for s in sims]
        analyses: list[AnalysisRow] = (
            session.query(AnalysisRow).filter(AnalysisRow.simulation_id.in_(sim_ids)).all()
            if sim_ids
            else []
        )
        analysis_ids = [a.id for a in analyses]
        competitors: list[CompetitorMentionRow] = (
            session.query(CompetitorMentionRow)
            .filter(CompetitorMentionRow.analysis_id.in_(analysis_ids))
            .all()
            if analysis_ids
            else []
        )
        hallucinations: list[HallucinationRow] = (
            session.query(HallucinationRow)
            .filter(HallucinationRow.analysis_id.in_(analysis_ids))
            .all()
            if analysis_ids
            else []
        )

        st.subheader(f"{biz.domain} — {biz.vertical or 'unknown'}")
        st.caption(
            f"run_id `{fmt_run_id(run_id)}` (`{run_id}`) · "
            f"started {run.started_at:%Y-%m-%d %H:%M UTC} · "
            f"cost {fmt_cost(run.cost_total_usd or Decimal('0'))}"
        )

        crawl_tab, audit_tab, simulate_tab, analyze_tab, errors_tab = st.tabs(
            ["Crawl", "Audit", "Simulate", "Analyze", "Errors / Raw"]
        )
        with crawl_tab:
            st.caption(_copy.RUN_TAB_INTROS["Crawl"])
            _render_crawl_tab(crawl)
        with audit_tab:
            st.caption(_copy.RUN_TAB_INTROS["Audit"])
            _render_audit_tab(audit, checks)
        with simulate_tab:
            st.caption(_copy.RUN_TAB_INTROS["Simulate"])
            _render_simulate_tab(run_id, sims)
        with analyze_tab:
            st.caption(_copy.RUN_TAB_INTROS["Analyze"])
            _render_analyze_tab(run_id, sims, analyses, competitors, hallucinations)
        with errors_tab:
            st.caption(_copy.RUN_TAB_INTROS["Errors / Raw"])
            _render_errors_tab(run)


def _render_crawl_tab(crawl: CrawlRow | None) -> None:
    if crawl is None:
        st.info(
            "No crawl recorded for this run yet — only audit and later phases "
            "produce a CrawlRow once a crawl actually executes."
        )
        return
    meta = crawl.metadata_json or {}
    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Pages crawled", fmt_count(crawl.pages_crawled))
    col_b.metric("Duration", fmt_duration(crawl.crawl_duration_ms / 1000))
    col_c.metric("Pages attempted", str(meta.get("pages_attempted", "—")))
    if "business_facts" in meta:
        with st.expander("Business facts (ground truth, JSON)"):
            st.json(meta["business_facts"])

    manifest = _try_load_manifest(crawl.snapshot_path)
    if manifest is None:
        st.caption(f"snapshot dir: `{crawl.snapshot_path}` (manifest not on disk)")
        return
    st.caption(f"snapshot dir: `{crawl.snapshot_path}`")
    pages = manifest.get("pages", [])
    if not pages:
        return
    table = [
        {
            "URL": p.get("url"),
            "Title": p.get("title"),
            "Status": p.get("status_code"),
            "Rendered (JS)": p.get("rendered"),
            "Tokens": fmt_count(int(p.get("token_count", 0))),
        }
        for p in pages
    ]
    st.dataframe(table, width="stretch", hide_index=True)
    if manifest.get("antibot_block"):
        st.warning(f"Antibot signal detected: {manifest['antibot_block']}")


def _render_audit_tab(audit: AuditRow | None, checks: list[CheckResultRow]) -> None:
    if audit is None:
        st.info("No audit recorded for this run yet.")
        return
    band, _color = fmt_band(audit.score_total, audit.score_max)
    col_a, col_b = st.columns(2)
    col_a.metric("Score", f"{audit.score_total:.1f} / {audit.score_max:.0f}")
    col_b.metric("Band", band)
    st.caption(f"completed {audit.completed_at:%Y-%m-%d %H:%M UTC}")

    rows = [
        {
            "Checker": cr.checker_id,
            "Status": cr.status,
            "Points": f"{cr.points_earned:.0f}/{cr.points_possible:.0f}",
            "Findings": fmt_count(len(cr.findings_json or [])),
        }
        for cr in checks
    ]
    st.dataframe(rows, width="stretch", hide_index=True)

    for cr in checks:
        findings = cr.findings_json or []
        if not findings:
            continue
        with st.expander(f"{cr.checker_id} — {fmt_count(len(findings))} finding(s)"):
            for f in findings:
                severity = f.get("severity", "info")
                emoji = {
                    "info": ":information_source:",
                    "warn": ":warning:",
                    "error": ":x:",
                }.get(severity, ":pushpin:")
                st.write(f"{emoji} **{f.get('message', '')}**")
                if f.get("location"):
                    st.caption(f.get("location"))
                if f.get("remediation_hint"):
                    st.caption(f"_Fix_: {f.get('remediation_hint')}")


def _render_simulate_tab(run_id: str, sims: list[SimulationRow]) -> None:
    if not sims:
        st.info(
            f"**{_copy.ERRORS['no_simulations_yet']['happened']}**  \n"
            f"{_copy.ERRORS['no_simulations_yet']['to_do']}"
        )
        if st.button("Open Advanced Trigger to run simulate →", key="goto_sim"):
            st.query_params["page"] = "trigger"
            st.query_params["prefill_run"] = run_id
            st.rerun()
        return
    grounded_count = sum(1 for s in sims if s.grounded)
    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Simulations", fmt_count(len(sims)))
    col_b.metric("Grounded %", f"{(grounded_count / len(sims) * 100):.0f}%")
    col_c.metric("Models", fmt_count(len({s.model_id for s in sims})))

    rows = [
        {
            "Query": s.query[:60] + ("…" if len(s.query) > 60 else ""),
            "Model": s.model_id,
            "Citations": fmt_count(len(s.citations_json or [])),
            "Tokens in": fmt_count(s.input_tokens),
            "Tokens out": fmt_count(s.output_tokens),
            "Cost": fmt_cost_tiny(s.cost_usd),
            "Latency": fmt_duration(s.latency_ms / 1000),
            "Grounded": s.grounded,
        }
        for s in sims
    ]
    st.dataframe(rows, width="stretch", hide_index=True)

    with st.expander("Inspect a single response"):
        idx = st.number_input(
            "Row index",
            min_value=0,
            max_value=len(sims) - 1,
            value=0,
            step=1,
            key="sim_inspect_idx",
        )
        chosen = sims[int(idx)]
        st.write(f"**Query**: {chosen.query}")
        st.write(f"**Model**: {chosen.model_id} ({chosen.provider})")
        st.write(
            f"**Cost**: {fmt_cost_tiny(chosen.cost_usd)} · "
            f"**Latency**: {fmt_duration(chosen.latency_ms / 1000)}"
        )
        st.markdown("---")
        st.write(chosen.response_text)
        if chosen.citations_json:
            st.markdown("**Citations**")
            st.dataframe(chosen.citations_json, width="stretch", hide_index=True)


def _render_analyze_tab(
    run_id: str,
    sims: list[SimulationRow],
    analyses: list[AnalysisRow],
    competitors: list[CompetitorMentionRow],
    hallucinations: list[HallucinationRow],
) -> None:
    if not analyses:
        st.info(
            f"**{_copy.ERRORS['no_analyses_yet']['happened']}**  \n"
            f"{_copy.ERRORS['no_analyses_yet']['to_do']}"
        )
        if sims and st.button(
            "Open Advanced Trigger to run analyze →", key="goto_analyze"
        ):
            st.query_params["page"] = "trigger"
            st.query_params["prefill_run"] = run_id
            st.rerun()
        return

    appeared = sum(1 for a in analyses if a.appeared)
    judged = sum(1 for a in analyses if a.judge_model != "none")
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Appeared", f"{fmt_count(appeared)}/{fmt_count(len(analyses))}")
    col_b.metric("Appearance rate", f"{(appeared / len(analyses) * 100):.0f}%")
    col_c.metric("LLM-judged", fmt_count(judged))
    col_d.metric("Hallucinations", fmt_count(len(hallucinations)))

    citation_counts: Counter[str] = Counter(a.citation_type for a in analyses)
    st.markdown("**Citation type breakdown**")
    st.dataframe(
        [
            {"Citation type": ct, "Count": fmt_count(n)}
            for ct, n in citation_counts.most_common()
        ],
        width="stretch",
        hide_index=True,
    )

    if competitors:
        comp_counts: Counter[str] = Counter(c.competitor_name for c in competitors)
        st.markdown("**Top competitors**")
        st.dataframe(
            [
                {"Competitor": name, "Mentions": fmt_count(count)}
                for name, count in comp_counts.most_common(20)
            ],
            width="stretch",
            hide_index=True,
        )

    if hallucinations:
        st.markdown("**Hallucinations** (LLM claim vs. ground truth)")
        st.dataframe(
            [
                {
                    "Claim type": h.claim_type,
                    "LLM claim": h.llm_claim,
                    "Ground truth": h.ground_truth,
                    "Severity": h.severity,
                }
                for h in hallucinations
            ],
            width="stretch",
            hide_index=True,
        )

    with st.expander("Inspect a single analysis"):
        idx = st.number_input(
            "Row index",
            min_value=0,
            max_value=len(analyses) - 1,
            value=0,
            step=1,
            key="analysis_inspect_idx",
        )
        chosen = analyses[int(idx)]
        st.write(
            f"**appeared**: {chosen.appeared} · **rank**: {chosen.rank} · "
            f"**citation_type**: {chosen.citation_type}"
        )
        st.write(
            f"**judge**: {chosen.judge_model} · "
            f"**cost**: {fmt_cost_tiny(chosen.judge_cost_usd)}"
        )
        if chosen.context_snippet:
            st.caption(chosen.context_snippet)
        with st.expander("Show full analysis JSON"):
            st.json(chosen.full_analysis_json or {})


def _render_errors_tab(run: RunRow) -> None:
    if run.errors_json:
        st.error(f"{fmt_count(len(run.errors_json))} error(s) recorded")
        with st.expander("Show recorded errors (JSON)", expanded=True):
            st.json(run.errors_json)
    else:
        st.success("No errors recorded for this run.")
    with st.expander("Show run config snapshot (JSON)"):
        st.json(run.config_snapshot_json or {})


def _status_glyph(row: dict[str, Any]) -> str:
    """Unicode glyph reflecting the run's progress.

    Matches the legend in ``copy.STATUS_LEGEND``.
    """
    if row["status"] == "errored":
        return "✗"
    if row["analysis_count"] > 0:
        return "●"
    if row["audit_id"] is not None:
        return "●"
    if row["crawl_id"] is not None:
        return "◐"
    return "○"


def _demo_session_run_ids() -> set[str]:
    """Run IDs associated with the current demo session, for badging."""
    demo = st.session_state.get("demo")
    if demo is None:
        return set()
    ids: set[str] = set()
    audit = getattr(demo, "run_id_audit", None)
    sim = getattr(demo, "run_id_sim", None)
    if audit:
        ids.add(audit)
    if sim:
        ids.add(sim)
    return ids


def _list_run_summaries() -> list[dict[str, Any]]:
    """Build the Run History table rows in one DB session."""
    with get_session() as session:
        runs = (
            session.query(RunRow)
            .options(joinedload(RunRow.business))
            .order_by(RunRow.started_at.desc())
            .limit(200)
            .all()
        )
        summaries: list[dict[str, Any]] = []
        for run in runs:
            crawl = session.query(CrawlRow).filter(CrawlRow.run_id == run.id).first()
            audit = session.query(AuditRow).filter(AuditRow.run_id == run.id).first()
            sim_count = (
                session.query(SimulationRow).filter(SimulationRow.run_id == run.id).count()
            )
            analysis_count = (
                session.query(AnalysisRow)
                .join(SimulationRow, AnalysisRow.simulation_id == SimulationRow.id)
                .filter(SimulationRow.run_id == run.id)
                .count()
            )
            biz: BusinessRow = run.business
            summaries.append(
                {
                    "run_id": run.id,
                    "domain": biz.domain,
                    "vertical": biz.vertical,
                    "started_at": run.started_at,
                    "status": _status_label(run, audit, crawl, analysis_count),
                    "score": audit.score_total if audit is not None else None,
                    "sim_count": sim_count,
                    "analysis_count": analysis_count,
                    "cost_usd": float(run.cost_total_usd or 0),
                    "audit_id": audit.id if audit is not None else None,
                    "crawl_id": crawl.id if crawl is not None else None,
                }
            )
        return summaries


def _status_label(
    run: RunRow,
    audit: AuditRow | None,
    crawl: CrawlRow | None,
    analysis_count: int,
) -> str:
    if run.errors_json:
        return "errored"
    if analysis_count > 0:
        return "analyzed"
    if audit is not None:
        return "audit done"
    if crawl is not None:
        return "crawl only"
    return "pending"


def _try_load_manifest(snapshot_path: str | None) -> dict[str, Any] | None:
    if not snapshot_path:
        return None
    path = Path(snapshot_path) / "manifest.json"
    if not path.exists():
        return None
    try:
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


__all__ = ["render"]
