"""Cross-model confidence aggregation (compute-on-read).

For each unique `query_hash` in a run, count how many models said the
business appeared. Agreement is the fraction of models that agree with the
majority verdict (so unanimous = 1.0 regardless of direction). The
`confidence` band is derived from that:

- "high"   — unanimous (agreement == 1.0)
- "medium" — majority (>= 0.6)
- "low"    — split

No materialized table; the join is a `groupby` on the AnalysisRow ↔
SimulationRow pair within one run, which Phase 5 will revisit if leaderboard
latency calls for it.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from aeo.persist.models import AnalysisRow, SimulationRow
from aeo.types.analyze import ConfidenceBand, QueryConfidence


def aggregate_run_confidence(session: Session, run_id: str) -> list[QueryConfidence]:
    """Return one `QueryConfidence` per distinct query_hash in the run."""
    rows = session.execute(
        select(
            SimulationRow.query_hash,
            SimulationRow.business_id,
            AnalysisRow.appeared,
        )
        .join(AnalysisRow, AnalysisRow.simulation_id == SimulationRow.id)
        .where(SimulationRow.run_id == run_id)
    ).all()

    grouped: dict[str, dict[str, int]] = defaultdict(
        lambda: {"n_models": 0, "n_appeared": 0, "business_id": 0}
    )
    for query_hash, business_id, appeared in rows:
        bucket = grouped[query_hash]
        bucket["n_models"] += 1
        bucket["business_id"] = int(business_id)
        if appeared:
            bucket["n_appeared"] += 1

    return [
        _summarize(query_hash=qh, **bucket) for qh, bucket in grouped.items()
    ]


def _summarize(
    *, query_hash: str, n_models: int, n_appeared: int, business_id: int
) -> QueryConfidence:
    """Roll one bucket into a `QueryConfidence`."""
    majority_count = max(n_appeared, n_models - n_appeared)
    agreement = majority_count / n_models
    return QueryConfidence(
        query_hash=query_hash,
        business_id=business_id,
        n_models=n_models,
        n_appeared=n_appeared,
        agreement=agreement,
        confidence=_band_for(agreement),
        disagreement_flag=agreement < 1.0,
    )


def _band_for(agreement: float) -> ConfidenceBand:
    if agreement >= 1.0:
        return "high"
    if agreement >= 0.6:
        return "medium"
    return "low"


__all__ = ["aggregate_run_confidence"]
