"""Single source of truth for filesystem paths.

Resolved at import time against `settings.paths`. All callers must use these
helpers — never hardcode relative paths. PRD §15 invariant 9: all paths
are `pathlib.Path`, never strings.
"""

from __future__ import annotations

from pathlib import Path

from aeo.config import settings


def data_dir() -> Path:
    """Root for runtime data (DB, snapshots, logs). Created if missing."""
    p = Path(settings.paths.data_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def output_dir() -> Path:
    """Root for client-facing artifacts (PDFs, asset bundles). Created if missing."""
    p = Path(settings.paths.output_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def snapshot_dir() -> Path:
    """Root for per-run snapshot blobs (HTML, raw LLM responses)."""
    p = Path(settings.paths.snapshot_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_dir() -> Path:
    """Root for structured JSON logs."""
    p = Path(settings.paths.log_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_snapshot_dir(run_id: str) -> Path:
    """Snapshot directory for a specific workflow run."""
    p = snapshot_dir() / run_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_crawl_dir(run_id: str, domain: str) -> Path:
    """Crawl snapshot directory for a (run, domain) pair."""
    p = run_snapshot_dir(run_id) / "crawl" / _safe_domain(domain)
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_simulations_dir(run_id: str, model_id: str) -> Path:
    """Raw LLM response snapshot directory for a (run, model) pair."""
    p = run_snapshot_dir(run_id) / "simulations" / _safe_filename(model_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_analyses_dir(run_id: str) -> Path:
    """Judge output snapshot directory for a run."""
    p = run_snapshot_dir(run_id) / "analyses"
    p.mkdir(parents=True, exist_ok=True)
    return p


def assets_dir(domain: str) -> Path:
    """Remediation asset bundle directory for a domain."""
    p = output_dir() / "assets" / _safe_domain(domain)
    p.mkdir(parents=True, exist_ok=True)
    return p


def reports_dir() -> Path:
    """PDF report output directory."""
    p = output_dir() / "reports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def spend_log() -> Path:
    """Append-only daily spend log used by `aeo costs`."""
    return log_dir() / "spend.jsonl"


def _safe_domain(domain: str) -> str:
    """Sanitize a domain string for use as a path component."""
    return _safe_filename(domain.replace("https://", "").replace("http://", "").rstrip("/"))


def _safe_filename(value: str) -> str:
    """Sanitize an arbitrary string for use as a path component."""
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in value)
