"""Perplexity (Sonar) client via the chat-completions REST endpoint.

Perplexity has native grounding (no tool kwarg). The REST call is
wrapped in `with_retries` for transient failures; auth failures (401/403)
raise `ProviderAuthError` and are *not* retried per `is_retryable`.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import httpx

from aeo.config import APIKeys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models_config import Provider
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query
from aeo.utils.http import async_client
from aeo.utils.retry import with_retries

log = get_logger(__name__)

_ENDPOINT = "https://api.perplexity.ai/chat/completions"


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    """Extract Citations from Perplexity's `citations` URL array."""
    urls = raw.get("citations") or []
    citations = [Citation(url=u, title=None, snippet=None, rank=i + 1) for i, u in enumerate(urls)]
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    choices = raw.get("choices") or []
    if not choices:
        return ""
    content = choices[0].get("message", {}).get("content", "")
    return str(content)


class PerplexityClient(ModelClient):
    provider: ClassVar[Provider] = "perplexity"
    env_var: ClassVar[str] = "PERPLEXITY_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        keys = APIKeys()
        secret = keys.perplexity_api_key
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider="perplexity", status_code=401, detail="missing PERPLEXITY_API_KEY"
            )

        body = {
            "model": self.spec.api_model_id,
            "messages": [{"role": "user", "content": query.text}],
        }
        headers = {"Authorization": f"Bearer {secret.get_secret_value()}"}

        async def _call() -> httpx.Response:
            async with async_client() as client:
                resp = await client.post(_ENDPOINT, json=body, headers=headers)
            if resp.status_code in (401, 403):
                raise ProviderAuthError(
                    provider="perplexity",
                    status_code=resp.status_code,
                    detail=resp.text,
                )
            resp.raise_for_status()
            return resp

        started = time.perf_counter()
        resp = await with_retries(_call)
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = resp.json()
        citations, grounded = _normalize(raw)
        usage = raw.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="perplexity",
            query=query.text,
            query_hash=query.hash,
            response_text=_response_text(raw),
            citations=citations,
            grounded=grounded,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
            raw_response_path=snapshot_path,
            run_at=datetime.now(UTC),
            raw=raw,
        )
