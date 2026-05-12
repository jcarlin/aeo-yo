"""Claude (Anthropic) client with the web_search tool.

The normalizer is a pure function so it can be unit-tested with crafted
JSON. The full `query()` path is exercised via VCR cassettes (Phase 3c).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import anthropic

from aeo.config import APIKeys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.grounding import grounding_kwargs
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models_config import Provider
from aeo.simulate.snapshot import write_response_snapshot
from aeo.types.simulate import Citation, ModelResponse, Query

log = get_logger(__name__)


def _normalize(raw: dict[str, Any]) -> tuple[list[Citation], bool]:
    """Extract Citations from a Claude web_search response."""
    citations: list[Citation] = []
    rank = 1
    for block in raw.get("content", []):
        if block.get("type") != "tool_result":
            continue
        for item in block.get("content", []) or []:
            if item.get("type") != "web_search_result":
                continue
            citations.append(
                Citation(
                    url=item.get("url"),
                    title=item.get("title"),
                    snippet=item.get("snippet"),
                    rank=rank,
                )
            )
            rank += 1
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    parts = [
        block.get("text", "") for block in raw.get("content", []) if block.get("type") == "text"
    ]
    return "".join(parts)


class AnthropicClient(ModelClient):
    provider: ClassVar[Provider] = "anthropic"
    env_var: ClassVar[str] = "ANTHROPIC_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        # Read APIKeys at call time so tests that monkey-patch env after import
        # pick up the override (the module-level singleton is frozen at import).
        keys = APIKeys()
        secret = keys.anthropic_api_key
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider="anthropic", status_code=401, detail="missing ANTHROPIC_API_KEY"
            )
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        async with anthropic.AsyncAnthropic(api_key=secret.get_secret_value()) as client:
            try:
                response = await client.messages.create(
                    model=self.spec.api_model_id,
                    max_tokens=2048,
                    messages=[{"role": "user", "content": query.text}],
                    **kwargs,
                )
            except anthropic.AuthenticationError as e:
                raise ProviderAuthError(
                    provider="anthropic", status_code=401, detail=str(e)
                ) from e
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = response.model_dump()
        citations, grounded = _normalize(raw)
        usage = raw.get("usage") or {}
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="anthropic",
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
