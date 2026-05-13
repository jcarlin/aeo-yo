"""Platform detection + per-platform crawl profile registry.

Detection is order-sensitive: profiles in `crawl_profiles.yaml` are tried
top-to-bottom, and the first profile whose signatures match wins. The
`raw_html` profile is both the precise match for hand-rolled HTML (via its
`fallback_requires` rule) and the unconditional last-resort fallback —
when nothing else matches, `detect_platform` returns `"raw_html"` rather
than raising.

This reverses Open Decision #5 (refuse-on-unknown) as of May 2026: an audit
of every consumer of `platform_id`/`PlatformProfile` showed nothing
downstream branches on it, and `ground_truth.extract_business_facts` has
regex fallbacks that work without platform-specific selectors. The gate
was friction without safety — see docs/PLATFORM-DETECTION-FALLBACK-PLAN.md.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_PROFILES_PATH = _REPO_ROOT / "config" / "crawl_profiles.yaml"

_GENERATOR_RE = re.compile(
    r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)["\']',
    flags=re.IGNORECASE,
)
_TEL_LINK_RE = re.compile(r'<a[^>]+href=["\']tel:', flags=re.IGNORECASE)


class UnregisteredPlatformError(Exception):
    """No longer raised at runtime by `detect_platform` (May 2026).

    Retained as a type so any future strict-mode caller (batch QA, CI smoke)
    can opt back into refusing unfingerprinted pages by checking for the
    `"raw_html"` fallback themselves and raising this. Carries the detected
    `<meta name="generator">` value (if any) for diagnostic dumps.
    """

    def __init__(self, *, generator: str | None, url: str | None = None):
        self.generator = generator
        self.url = url
        gen = f" (generator={generator!r})" if generator else ""
        loc = f" at {url}" if url else ""
        super().__init__(
            f"No registered crawl profile matched the page{loc}{gen}. "
            "Add a profile to config/crawl_profiles.yaml before crawling this platform."
        )


class FallbackRequires(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tel_link: bool = False
    no_unknown_generator: bool = False


class Signatures(BaseModel):
    model_config = ConfigDict(extra="forbid")
    html_contains: list[str] = Field(default_factory=list)
    meta_generator_prefix: list[str] = Field(default_factory=list)
    header_server_contains: list[str] = Field(default_factory=list)
    fallback_requires: FallbackRequires | None = None


class GroundTruthSelectors(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone_selectors: list[str] = Field(default_factory=list)
    address_selectors: list[str] = Field(default_factory=list)
    hours_selectors: list[str] = Field(default_factory=list)
    services_selectors: list[str] = Field(default_factory=list)


class PlatformProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform_id: str
    signatures: Signatures
    requires_js: bool = False
    wait_for: str | None = None
    ground_truth_selectors: GroundTruthSelectors = Field(default_factory=GroundTruthSelectors)


@lru_cache(maxsize=4)
def load_profiles(path: Path | None = None) -> dict[str, PlatformProfile]:
    """Load and cache the platform profile registry from YAML."""
    profiles_path = path or _DEFAULT_PROFILES_PATH
    raw = yaml.safe_load(profiles_path.read_text(encoding="utf-8")) or {}
    profiles: dict[str, PlatformProfile] = {}
    for platform_id, body in raw.items():
        body_with_id = {"platform_id": platform_id, **body}
        profiles[platform_id] = PlatformProfile.model_validate(body_with_id)
    return profiles


def read_generator(html: str) -> str | None:
    match = _GENERATOR_RE.search(html)
    return match.group(1).strip() if match else None


def _matches_known_signatures(profile: PlatformProfile, html: str, server: str) -> bool:
    sigs = profile.signatures
    if any(needle in html for needle in sigs.html_contains):
        return True
    generator = read_generator(html) or ""
    if any(generator.startswith(prefix) for prefix in sigs.meta_generator_prefix):
        return True
    return any(needle.lower() in server.lower() for needle in sigs.header_server_contains)


def _matches_fallback(profile: PlatformProfile, html: str) -> bool:
    sigs = profile.signatures
    requires = sigs.fallback_requires
    if requires is None:
        return False
    if requires.tel_link and not _TEL_LINK_RE.search(html):
        return False
    if requires.no_unknown_generator:
        gen = read_generator(html)
        if gen and gen != "":
            return False
    return True


def detect_platform(
    *,
    html: str,
    headers: dict[str, str] | None = None,
    url: str | None = None,
    profiles: dict[str, PlatformProfile] | None = None,
) -> str:
    """Identify the publishing platform behind a fetched page.

    Returns the platform_id of the first matching profile. If no signature
    matches and the precise `fallback_requires` check fails, falls back to
    the `raw_html` profile so the crawl can continue with generic selectors.
    Never raises — see the module docstring for the rationale.
    """
    profiles = profiles if profiles is not None else load_profiles()
    server = ""
    if headers:
        for name, value in headers.items():
            if name.lower() == "server":
                server = value
                break

    fallback_id: str | None = None
    fallback_profile: PlatformProfile | None = None
    for platform_id, profile in profiles.items():
        if profile.signatures.fallback_requires is not None:
            fallback_id = platform_id
            fallback_profile = profile
            continue
        if _matches_known_signatures(profile, html, server):
            return platform_id

    if fallback_id and fallback_profile and _matches_fallback(fallback_profile, html):
        return fallback_id

    # Unconditional last resort. `raw_html` is the generic profile; if it
    # isn't in the registry the configuration is broken and a KeyError
    # downstream is the right signal.
    return "raw_html"
