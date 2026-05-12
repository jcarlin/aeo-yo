"""Persist QueryAnalysis → AnalysisRow + CompetitorMentionRow + HallucinationRow.

Idempotent re-insert: every call deletes prior AnalysisRows for the run
(scoped via SimulationRow.run_id) and re-inserts fresh. `cascade="all,
delete-orphan"` on AnalysisRow.competitor_mentions / .hallucinations clears
the dependent rows.

This pattern matches Phase 2's `persist_audit`. Versioning by `analyzed_at`
is automatic — fresh inserts get a new `_utcnow` timestamp.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from aeo.persist.models import (
    AnalysisRow,
    CompetitorMentionRow,
    HallucinationRow,
    SimulationRow,
)
from aeo.types.analyze import QueryAnalysis
from aeo.types.business import BusinessProfile


def persist_analyses(
    *,
    session: Session,
    run_id: str,
    analyses: list[QueryAnalysis],
    simulation_ids: list[int],
    business: BusinessProfile,
) -> list[AnalysisRow]:
    """Delete-then-insert. Returns the freshly inserted AnalysisRow list."""
    if len(analyses) != len(simulation_ids):
        raise ValueError(
            f"analyses ({len(analyses)}) and simulation_ids ({len(simulation_ids)}) "
            "must be the same length"
        )

    _delete_existing_for_run(session, run_id)

    inserted: list[AnalysisRow] = []
    now = datetime.now(UTC)
    for analysis, simulation_id in zip(analyses, simulation_ids, strict=True):
        row = AnalysisRow(
            simulation_id=simulation_id,
            appeared=analysis.appeared,
            appearance_confidence=analysis.appearance_confidence,
            rank=analysis.rank,
            citation_type=analysis.citation_type,
            context_snippet=analysis.context_snippet,
            context_accuracy=analysis.context_accuracy,
            sentiment=analysis.sentiment,
            judge_model=analysis.judge_model,
            judge_cost_usd=analysis.judge_cost_usd,
            judge_reasoning=analysis.judge_reasoning,
            full_analysis_json=json.loads(analysis.model_dump_json()),
            created_at=now,
            analyzed_at=now,
        )
        session.add(row)
        session.flush()
        for competitor in analysis.competitors_mentioned:
            session.add(
                CompetitorMentionRow(
                    analysis_id=row.id,
                    competitor_name=competitor.name,
                    competitor_url=competitor.url,
                    rank=competitor.rank,
                    context_snippet=competitor.context_snippet,
                    vertical=business.vertical,
                    city=business.location.city,
                )
            )
        for hallucination in analysis.hallucinations:
            session.add(
                HallucinationRow(
                    analysis_id=row.id,
                    claim_type=hallucination.claim_type,
                    llm_claim=hallucination.llm_claim,
                    ground_truth=hallucination.ground_truth,
                    severity=hallucination.severity,
                )
            )
        inserted.append(row)
    session.flush()
    return inserted


def _delete_existing_for_run(session: Session, run_id: str) -> None:
    """Delete AnalysisRows whose simulation is in the given run (cascade clears children)."""
    sim_ids_subq = select(SimulationRow.id).where(SimulationRow.run_id == run_id)
    rows_to_delete = session.execute(
        select(AnalysisRow).where(AnalysisRow.simulation_id.in_(sim_ids_subq))
    ).scalars().all()
    for row in rows_to_delete:
        session.delete(row)
    session.flush()


__all__ = ["persist_analyses"]
