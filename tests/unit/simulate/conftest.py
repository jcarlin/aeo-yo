"""Shared fixtures for simulate unit tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from aeo.types.business import BusinessProfile, Location


@pytest.fixture
def make_business():
    def _make(
        *,
        domain: str = "example.com",
        name: str = "Acme Plumbing",
        vertical: str = "plumbing",
        city: str = "Denver",
        state: str = "CO",
        neighborhood: str = "Capitol Hill",
    ) -> BusinessProfile:
        return BusinessProfile(
            domain=domain,
            name=name,
            vertical=vertical,
            location=Location(city=city, state=state, neighborhood=neighborhood),
        )

    return _make


@pytest.fixture
def tmp_vertical_yaml(tmp_path: Path):
    def _make(
        *,
        vertical: str = "plumbing",
        templates: dict[str, list[str]] | None = None,
    ) -> Path:
        data = {
            "vertical": vertical,
            "display_name": vertical.title(),
            "schema_org_type": "Plumber",
            "nap_required": True,
            "common_services": ["service A"],
            "query_templates": templates
            or {
                "direct": ["best {vertical} in {city}"],
                "branded": ["{business_name} reviews"],
            },
            "hallucination_check_facts": ["phone_number"],
        }
        path = tmp_path / f"{vertical}.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    return _make
