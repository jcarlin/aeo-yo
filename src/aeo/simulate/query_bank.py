"""Query bank construction from vertical YAML templates.

Loads a vertical's `query_templates` block, interpolates business and
location placeholders, expands combinatorially across all `QueryShape`
buckets, and dedupes on rendered text.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

import yaml

from aeo.simulate.exceptions import VerticalConfigError
from aeo.types.business import BusinessProfile
from aeo.types.simulate import Query, QueryShape

_SHAPES: tuple[QueryShape, ...] = get_args(QueryShape)


def build_query_bank(
    *,
    business: BusinessProfile,
    vertical_path: Path,
    year: int | None = None,
) -> list[Query]:
    """Build a deduped query bank from a vertical YAML.

    Placeholders supported: `{business_name}`, `{city}`, `{neighborhood}`
    (falls back to city), `{year}` (defaults to current UTC year),
    `{vertical}`.
    """
    if not vertical_path.exists():
        raise VerticalConfigError(path=str(vertical_path), reason="file not found")
    with vertical_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "query_templates" not in data:
        raise VerticalConfigError(
            path=str(vertical_path), reason="missing `query_templates` section"
        )
    templates = data["query_templates"]
    if not isinstance(templates, dict):
        raise VerticalConfigError(
            path=str(vertical_path), reason="`query_templates` must be a mapping"
        )

    context: dict[str, str] = {
        "business_name": business.name,
        "city": business.location.city,
        "neighborhood": business.location.neighborhood or business.location.city,
        "year": str(year if year is not None else datetime.now(UTC).year),
        "vertical": business.vertical,
    }

    seen: set[str] = set()
    queries: list[Query] = []

    for shape in _SHAPES:
        entries = templates.get(shape) or []
        for idx, raw in enumerate(entries):
            try:
                rendered = raw.format(**context)
            except KeyError as e:
                raise VerticalConfigError(
                    path=str(vertical_path),
                    reason=f"unknown placeholder {e} in {shape}[{idx}]",
                ) from e
            if rendered in seen:
                continue
            seen.add(rendered)
            queries.append(
                Query(
                    text=rendered,
                    shape=shape,
                    template_id=f"{shape}[{idx}]",
                    interpolated_from=raw,
                    business_context=context.copy(),
                )
            )
    return queries
