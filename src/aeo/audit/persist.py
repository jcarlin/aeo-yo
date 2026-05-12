"""Persist AuditResult → AuditRow + CheckResultRow.

The audit produces one AuditRow (composite verdict) and 10 CheckResultRows
(per-checker breakdowns) linked back to the run. Findings are stored as JSON
on each row for fast inspection without a join.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from aeo.persist.models import AuditRow, CheckResultRow
from aeo.types.audit import AuditResult


def persist_audit(*, session: Session, audit: AuditResult) -> AuditRow:
    """Insert AuditRow + per-checker CheckResultRows for this audit."""
    findings_summary = [
        {
            "checker_id": cr.checker_id,
            "status": cr.status,
            "points_earned": cr.points_earned,
            "points_possible": cr.points_possible,
            "findings": [f.model_dump() for f in cr.findings],
        }
        for cr in audit.check_results
    ]

    row = AuditRow(
        run_id=audit.run_id,
        score_total=audit.score_total,
        score_max=audit.score_max,
        band=audit.band,
        findings_json=findings_summary,
        completed_at=audit.completed_at,
    )
    session.add(row)
    session.flush()

    for cr in audit.check_results:
        cr_row = CheckResultRow(
            audit_id=row.id,
            checker_id=cr.checker_id,
            points_earned=cr.points_earned,
            points_possible=cr.points_possible,
            status=cr.status,
            findings_json=[json.loads(f.model_dump_json()) for f in cr.findings],
        )
        session.add(cr_row)
    session.flush()
    return row
