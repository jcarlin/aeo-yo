"""Snapshot/DB atomic order: blob first, then row.

If persist_simulation crashes after client.query() returned (which
already wrote the blob), the blob exists on disk and no SimulationRow
is in the database.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from aeo.persist.models import BusinessRow, RunRow, SimulationRow
from aeo.simulate import runner as runner_mod
from aeo.simulate.runner import run_simulate


async def test_crash_between_snapshot_and_db_leaves_blob_no_row(
    in_memory_db,
    tmp_data_dir: Path,
    make_business,
    tmp_vertical_yaml,
    fake_client,
) -> None:
    biz = BusinessRow(domain="x.example", name="X", vertical="plumbing", city="Denver")
    in_memory_db.add(biz)
    in_memory_db.flush()
    in_memory_db.add(RunRow(id="r-atomic-1", business_id=biz.id))
    in_memory_db.flush()

    vertical = tmp_vertical_yaml(templates={"direct": ["a {city}"]})

    def _boom(*_args, **_kwargs):
        raise RuntimeError("simulated DB crash")

    with (
        patch.object(runner_mod, "persist_simulation", _boom),
        pytest.raises(RuntimeError, match="simulated DB crash"),
    ):
        await run_simulate(
            run_id="r-atomic-1",
            business_id=biz.id,
            business=make_business(),
            vertical_path=vertical,
            clients=[fake_client],
            session=in_memory_db,
            yes=True,
            force=True,
        )

    snapshots = list(
        (tmp_data_dir / "data" / "snapshots" / "r-atomic-1" / "simulations").rglob("*.json")
    )
    assert len(snapshots) == 1, f"expected exactly 1 blob, found {snapshots}"
    rows = in_memory_db.query(SimulationRow).all()
    assert rows == [], "no DB row when persist crashed"
