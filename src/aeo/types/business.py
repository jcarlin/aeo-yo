"""Business profile and location types."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str
    state: str | None = None
    country: str = "US"
    neighborhood: str | None = None


class BusinessFacts(BaseModel):
    """Ground-truth facts extracted from a crawled site.

    Used by analyze.hallucination to compare against LLM-stated claims.
    Every field is optional — extraction is best-effort.
    """

    model_config = ConfigDict(extra="forbid")

    phone: str | None = None
    address: str | None = None
    business_hours: str | None = None
    services_listed: list[str] = Field(default_factory=list)
    years_in_business: int | None = None
    email: str | None = None


class BusinessProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain: str
    name: str
    vertical: str
    location: Location
    phone: str | None = None
    address: str | None = None
    services: list[str] = Field(default_factory=list)
    geo_lat: float | None = None
    geo_lon: float | None = None
    business_hours: str | None = None
    years_in_business: int | None = None
