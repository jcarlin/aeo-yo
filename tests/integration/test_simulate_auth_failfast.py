"""401/403 from a provider must NOT retry; runner surfaces ProviderAuthError."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.perplexity import PerplexityClient
from aeo.simulate.models_config import ModelSpec
from aeo.types.simulate import Query


async def test_perplexity_401_does_not_retry(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> None:
    monkeypatch.setenv("PERPLEXITY_API_KEY", "sk-test")
    spec = ModelSpec(
        provider="perplexity",
        api_model_id="sonar-pro",
        cost_input_per_mtok=Decimal("3"),
        cost_output_per_mtok=Decimal("15"),
        grounding="native",
    )
    client = PerplexityClient(model_id="sonar-pro", spec=spec)

    call_count = 0

    class _MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, *_args, **_kwargs):
            nonlocal call_count
            call_count += 1
            return httpx.Response(401, text="unauthorized")

    monkeypatch.setattr(
        "aeo.simulate.models.perplexity.async_client",
        lambda *_a, **_kw: _MockClient(),
    )

    q = Query(
        text="best plumber",
        shape="direct",
        template_id="direct[0]",
        interpolated_from="best plumber",
        business_context={},
    )
    with pytest.raises(ProviderAuthError) as exc:
        await client.query(q, run_id="r-auth-1")
    assert exc.value.status_code == 401
    assert call_count == 1, f"expected exactly 1 attempt, got {call_count}"
