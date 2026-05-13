"""End-to-end crawl integration tests against local fixture sites.

Tests the full ingest pipeline (fetch → platform-detect → antibot → parse →
ground-truth → snapshot → CrawlResult) using a FileFetcher reading from
`tests/fixtures/sites/`. The production fetcher (Crawl4AI/httpx) is
exercised by the live smoke gate, not by these automated tests.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pytest

from aeo.crawl import ingest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sites"


def _file_url(fixture_name: str) -> str:
    return f"https://{fixture_name}.example/"


def _make_fixture_fetcher(fixtures: Iterable[str]) -> ingest.FileFetcher:
    """FileFetcher mapping each `fixture_name` URL to its fixture dir."""
    mapping: dict[str, Path] = {_file_url(name): FIXTURES / name for name in fixtures}
    return ingest.FileFetcher(url_to_fixture_dir=mapping)


@pytest.mark.parametrize(
    ("fixture", "expected_phone_digits", "address_substr"),
    [
        ("wordpress", "3035550142", "1820 Welton"),
        ("wix", "7205550199", "2400 S Peoria"),
        ("squarespace", "3035550175", "3025 Pearl"),
        ("webflow", "9705550188", "425 W Mountain"),
        ("duda", "3035550204", "1801 California"),
        ("raw_html", "3035550167", "7100 W Colfax"),
        ("react_spa", "7205550212", "235 Fillmore"),
    ],
)
async def test_crawl_e2e_each_platform_fixture(
    tmp_data_dir: Path,
    fixture: str,
    expected_phone_digits: str,
    address_substr: str,
) -> None:
    fetcher = _make_fixture_fetcher([fixture])
    result = await ingest.crawl_site(
        url=_file_url(fixture),
        run_id=f"run-{fixture}",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    assert result.domain == f"{fixture}.example"
    assert result.pages_succeeded == 1
    # Ground truth populated.
    assert result.business_facts.phone is not None
    digits = "".join(ch for ch in result.business_facts.phone if ch.isdigit())
    assert digits.endswith(expected_phone_digits)
    assert result.business_facts.address is not None
    assert address_substr.lower() in result.business_facts.address.lower()
    # Snapshot dir exists with the page blob.
    assert result.snapshot_dir.exists()
    assert any(result.snapshot_dir.glob("*.html"))
    # No antibot block on a normal fixture.
    assert result.antibot_block is None


async def test_render_mode_diff_visible_for_react_spa(tmp_data_dir: Path) -> None:
    """The plan's manual gate: at least one fixture shows substantial JS/no-JS divergence."""
    fetcher = _make_fixture_fetcher(["react_spa"])
    result = await ingest.crawl_site(
        url=_file_url("react_spa"),
        run_id="run-spa-diff",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    rendered = result.pages[0]
    no_js = result.no_js_pages[rendered.url]
    rendered_size = len(rendered.markdown or "")
    no_js_size = len(no_js.markdown or "")
    assert no_js_size < rendered_size, (
        f"expected rendered DOM to be larger than no-JS DOM "
        f"(rendered={rendered_size}, no_js={no_js_size})"
    )


async def test_cloudflare_challenge_recorded_not_crashed(tmp_data_dir: Path) -> None:
    fetcher = _make_fixture_fetcher(["cloudflare_challenge"])
    result = await ingest.crawl_site(
        url=_file_url("cloudflare_challenge"),
        run_id="run-cf",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    assert result.antibot_block is not None
    assert result.antibot_block.platform == "cloudflare"


async def test_unregistered_platform_falls_back_to_raw_html(tmp_data_dir: Path) -> None:
    """An unknown CMS should crawl successfully under the raw_html profile.

    Reversal of Open Decision #5: nothing downstream branches on platform_id,
    so refusing on unknown was friction without safety. See
    docs/PLATFORM-DETECTION-FALLBACK-PLAN.md.
    """
    fetcher = _make_fixture_fetcher(["unregistered"])
    result = await ingest.crawl_site(
        url=_file_url("unregistered"),
        run_id="run-unreg",
        fetcher=fetcher,
        max_depth=0,
        max_pages=1,
    )
    assert result.platform_id == "raw_html"
    assert result.pages_succeeded >= 1
