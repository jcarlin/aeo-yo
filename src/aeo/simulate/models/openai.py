"""GPT (OpenAI) client via the Responses API with the web_search_preview tool.

Normalizer is a pure fn that parses `url_citation` annotations off
`output_text` blocks. Full `query()` exercised via VCR in 3c.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

import openai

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
    """Extract Citations from url_citation annotations in Responses API output."""
    citations: list[Citation] = []
    rank = 1
    for output in raw.get("output", []):
        if output.get("type") != "message":
            continue
        for block in output.get("content", []) or []:
            for ann in block.get("annotations", []) or []:
                if ann.get("type") != "url_citation":
                    continue
                citations.append(
                    Citation(
                        url=ann.get("url"),
                        title=ann.get("title"),
                        snippet=None,
                        rank=rank,
                    )
                )
                rank += 1
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    parts: list[str] = []
    for output in raw.get("output", []):
        if output.get("type") != "message":
            continue
        for block in output.get("content", []) or []:
            if block.get("type") == "output_text":
                parts.append(block.get("text", ""))
    return "".join(parts)


class OpenAIClient(ModelClient):
    provider: ClassVar[Provider] = "openai"
    env_var: ClassVar[str] = "OPENAI_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        keys = APIKeys()
        secret = keys.openai_api_key
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider="openai", status_code=401, detail="missing OPENAI_API_KEY"
            )
        client = openai.AsyncOpenAI(api_key=secret.get_secret_value())
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        try:
            response = await client.responses.create(
                model=self.spec.api_model_id, input=query.text, **kwargs
            )
        except openai.AuthenticationError as e:
            raise ProviderAuthError(provider="openai", status_code=401, detail=str(e)) from e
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
            provider="openai",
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
