"""Simulate unit-test fixtures.

Most fixtures (`make_business`, `tmp_vertical_yaml`, `fake_client`,
`in_memory_db`, `tmp_data_dir`) are defined in `tests/conftest.py` so
integration tests can use them too. This file is intentionally minimal
and exists for any future simulate-unit-only fixtures.
"""

from __future__ import annotations
