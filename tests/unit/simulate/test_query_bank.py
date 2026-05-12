"""Tests for query bank construction."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aeo.simulate.exceptions import VerticalConfigError
from aeo.simulate.query_bank import build_query_bank


def test_build_query_bank_interpolates_business_and_location(
    make_business, tmp_vertical_yaml
) -> None:
    business = make_business(name="Acme Plumbing", city="Denver", neighborhood="LoDo")
    path = tmp_vertical_yaml(
        templates={
            "direct": ["best plumber in {city}"],
            "branded": ["{business_name} {city} reviews"],
        }
    )
    queries = build_query_bank(business=business, vertical_path=path)
    texts = {q.text for q in queries}
    assert "best plumber in Denver" in texts
    assert "Acme Plumbing Denver reviews" in texts


def test_build_query_bank_assigns_template_ids_and_shapes(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(
        templates={"direct": ["a {city}", "b {city}"], "problem": ["c {city}"]}
    )
    queries = build_query_bank(business=business, vertical_path=path)
    ids = {q.template_id: q.shape for q in queries}
    assert ids["direct[0]"] == "direct"
    assert ids["direct[1]"] == "direct"
    assert ids["problem[0]"] == "problem"


def test_build_query_bank_dedupes_identical_text(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(
        templates={"direct": ["best plumber in {city}", "best plumber in {city}"]}
    )
    queries = build_query_bank(business=business, vertical_path=path)
    assert len(queries) == 1


def test_build_query_bank_year_defaults_to_current_year(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(templates={"direct": ["best plumber {year}"]})
    queries = build_query_bank(business=business, vertical_path=path)
    assert queries[0].text == f"best plumber {datetime.now(UTC).year}"


def test_build_query_bank_year_override(make_business, tmp_vertical_yaml) -> None:
    business = make_business()
    path = tmp_vertical_yaml(templates={"direct": ["best plumber {year}"]})
    queries = build_query_bank(business=business, vertical_path=path, year=2030)
    assert queries[0].text == "best plumber 2030"


def test_build_query_bank_missing_yaml_raises(make_business, tmp_path: Path) -> None:
    bogus = tmp_path / "nope.yaml"
    with pytest.raises(VerticalConfigError):
        build_query_bank(business=make_business(), vertical_path=bogus)


def test_build_query_bank_missing_template_section_raises(make_business, tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("vertical: x\n", encoding="utf-8")
    with pytest.raises(VerticalConfigError):
        build_query_bank(business=make_business(), vertical_path=path)


def test_build_query_bank_records_business_context(make_business, tmp_vertical_yaml) -> None:
    business = make_business(name="Acme", city="Denver")
    path = tmp_vertical_yaml(templates={"direct": ["{city}"]})
    queries = build_query_bank(business=business, vertical_path=path)
    ctx = queries[0].business_context
    assert ctx["business_name"] == "Acme"
    assert ctx["city"] == "Denver"
