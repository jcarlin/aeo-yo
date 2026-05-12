"""Remediation asset types."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

AssetType = Literal[
    "llms_txt",
    "robots_txt",
    "agents_md",
    "schema_org",
    "sitemap",
    "deploy_instructions",
]


class Asset(BaseModel):
    """One generated remediation asset."""

    model_config = ConfigDict(extra="forbid")

    asset_type: AssetType
    filename: Path  # e.g., Path("llms.txt"), Path("schema.json")
    content: str
    content_hash: str  # sha256 hex
    version: int = 1
    generated_at: AwareDatetime
    media_type: str = "text/plain"  # for HTTP-friendly future API


class RemediationBundle(BaseModel):
    """Full bundle of assets generated for one domain."""

    model_config = ConfigDict(extra="forbid")

    domain: str
    run_id: str
    assets: list[Asset] = Field(default_factory=list)
    output_dir: Path
    generated_at: AwareDatetime
