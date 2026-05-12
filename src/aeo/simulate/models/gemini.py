"""Gemini (google-genai) client with the google_search tool."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar, cast

from google import genai
from google.genai.types import GenerateContentConfigDict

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
    """Extract Citations from Gemini grounding_chunks (skips entries without uri)."""
    citations: list[Citation] = []
    candidates = raw.get("candidates") or []
    if not candidates:
        return [], False
    grounding_metadata = candidates[0].get("grounding_metadata") or {}
    chunks = grounding_metadata.get("grounding_chunks") or []
    rank = 1
    for chunk in chunks:
        web = chunk.get("web") or {}
        uri = web.get("uri")
        if not uri:
            continue
        citations.append(Citation(url=uri, title=web.get("title"), snippet=None, rank=rank))
        rank += 1
    return citations, len(citations) > 0


def _response_text(raw: dict[str, Any]) -> str:
    candidates = raw.get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts)


def _is_genai_auth_error(exc: BaseException) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return code in (401, 403)


class GeminiClient(ModelClient):
    provider: ClassVar[Provider] = "google"
    env_var: ClassVar[str] = "GOOGLE_API_KEY"

    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        keys = APIKeys()
        secret = keys.google_api_key
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider="google", status_code=401, detail="missing GOOGLE_API_KEY"
            )
        client = genai.Client(api_key=secret.get_secret_value())
        kwargs = grounding_kwargs(self.spec)

        started = time.perf_counter()
        try:
            response = await client.aio.models.generate_content(
                model=self.spec.api_model_id,
                contents=query.text,
                config=cast(GenerateContentConfigDict, kwargs),
            )
        except Exception as e:
            if _is_genai_auth_error(e):
                raise ProviderAuthError(provider="google", status_code=401, detail=str(e)) from e
            raise
        latency_ms = int((time.perf_counter() - started) * 1000)

        raw = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        citations, grounded = _normalize(raw)
        usage = raw.get("usage_metadata") or {}
        in_tok = int(usage.get("prompt_token_count", 0))
        out_tok = int(usage.get("candidates_token_count", 0))
        cost = (
            Decimal(in_tok) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(out_tok) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        snapshot_path = write_response_snapshot(
            run_id=run_id, model_id=self.model_id, query_hash=query.hash, raw=raw
        )

        return ModelResponse(
            model_id=self.model_id,
            provider="google",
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
