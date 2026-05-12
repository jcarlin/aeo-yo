"""LangGraph workflow audit node (`aeo.orchestrate.workflow`).

Phase 2 DAG: [start] → [crawl] → [audit] → [end].

Verifies that the audit node runs after crawl, populates `audit_result`, and
the SqliteSaver checkpoint records the audit verdict.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aeo.audit import runner as audit_runner
from aeo.crawl.ingest import FileFetcher
from aeo.orchestrate import workflow
from aeo.types.business import BusinessProfile, Location
from aeo.types.crawl import CrawlResult
from aeo.types.workflow import WorkflowState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


def _state(run_id: str, fixture: str) -> WorkflowState:
    return WorkflowState(
        run_id=run_id,
        business=BusinessProfile(
            domain=f"{fixture}.example",
            name=fixture.title(),
            vertical="generic",
            location=Location(city="Denver", state="CO"),
        ),
        vertical="generic",
        location=Location(city="Denver", state="CO"),
        started_at=datetime.now(UTC),
    )


async def test_audit_node_runs_after_crawl(tmp_data_dir: Path) -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        cfg = {"configurable": {"thread_id": "run-audit-1"}}
        result = await graph.ainvoke(_state("run-audit-1", "wordpress"), config=cfg)

    assert result["crawl_result"] is not None
    audit = result["audit_result"]
    assert audit is not None
    assert audit.run_id == "run-audit-1"
    # WordPress fixture has robots.txt + sitemap + JSON-LD → score should be > 30
    assert audit.score_total > 30.0
    assert audit.score_max == 100.0
    assert len(audit.check_results) == 10


async def test_audit_node_checkpoint_recoverable(tmp_data_dir: Path) -> None:
    fetcher = FileFetcher(url_to_fixture_dir={"https://raw_html.example/": FIXTURES / "raw_html"})
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"
    cfg = {"configurable": {"thread_id": "run-audit-2"}}

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        await graph.ainvoke(_state("run-audit-2", "raw_html"), config=cfg)

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        snap = await graph.aget_state(config=cfg)

    assert snap is not None
    assert snap.values["audit_result"] is not None


async def test_resume_between_crawl_and_audit_completes(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Crawl checkpoints succeed; audit fails first time. Resuming re-runs audit only."""
    fetcher = FileFetcher(url_to_fixture_dir={"https://wordpress.example/": FIXTURES / "wordpress"})
    checkpoint_path = tmp_data_dir / "checkpoints.sqlite"
    cfg = {"configurable": {"thread_id": "run-audit-resume"}}

    real_run_audit = audit_runner.run_audit
    calls = {"n": 0}

    def flaky_run_audit(crawl: CrawlResult, *, run_id: str):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated post-crawl crash")
        return real_run_audit(crawl, run_id=run_id)

    monkeypatch.setattr(workflow.audit_runner, "run_audit", flaky_run_audit)

    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        with pytest.raises(RuntimeError, match="simulated post-crawl crash"):
            await graph.ainvoke(_state("run-audit-resume", "wordpress"), config=cfg)

        snap_after_fail = await graph.aget_state(config=cfg)
        assert snap_after_fail.values.get("crawl_result") is not None
        assert snap_after_fail.values.get("audit_result") is None

    # Resume with same checkpoint: audit succeeds, crawl is NOT re-run.
    crawl_calls_before = calls["n"]
    async with workflow.build_graph(
        fetcher=fetcher,
        checkpoint_path=checkpoint_path,
        crawl_max_depth=0,
    ) as graph:
        result = await graph.ainvoke(None, config=cfg)

    assert result["audit_result"] is not None
    assert result["audit_result"].run_id == "run-audit-resume"
    # Only one further audit call (the successful retry).
    assert calls["n"] == crawl_calls_before + 1
