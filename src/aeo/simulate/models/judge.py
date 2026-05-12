"""Anthropic-backed LLM-as-judge client.

Lives in `simulate/models/` to honor §15.5 ("all LLM calls in
simulate/models/") even though it isn't a `ModelClient` subclass — the
ModelClient ABC is for query-bank simulation, not structured-output judging,
and forcing inheritance just so we can `raise NotImplementedError` from
`query()` would trip `tests/test_no_stubs.py` for no real benefit.

The judge uses Anthropic's tool-use mechanism for structured output: the
`emit_query_analysis` "tool" is declared with `QueryAnalysis`'s JSON schema
(minus the two host-filled fields), and `tool_choice` forces the model to
respond by calling that tool. The tool's input dict is then validated into a
`QueryAnalysis` Pydantic model.

Cost computation uses the same per-MTok arithmetic as `AnthropicClient`.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import anthropic

from aeo.config import APIKeys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models_config import ModelSpec
from aeo.types.analyze import QueryAnalysis

log = get_logger(__name__)

_TOOL_NAME = "emit_query_analysis"
# Fields the host fills in after the LLM emits its tool call. The LLM never
# sees these in the schema, so it can't try to fabricate them.
_HOST_FILLED_FIELDS = {"judge_model", "judge_cost_usd"}


def _judge_input_schema() -> dict[str, Any]:
    """Strip host-filled fields from `QueryAnalysis`'s JSON schema."""
    schema = QueryAnalysis.model_json_schema()
    properties = dict(schema.get("properties", {}))
    for field in _HOST_FILLED_FIELDS:
        properties.pop(field, None)
    required = [r for r in schema.get("required", []) if r not in _HOST_FILLED_FIELDS]
    schema["properties"] = properties
    schema["required"] = required
    return schema


class JudgeClient:
    """One-shot structured-output Anthropic call. Wraps `AsyncAnthropic`.

    Construct with the same `(model_id, spec)` shape as ModelClient subclasses
    for consistency, but no inheritance — see module docstring.
    """

    def __init__(self, *, model_id: str, spec: ModelSpec) -> None:
        if spec.provider != "anthropic":
            raise ValueError(
                f"JudgeClient requires anthropic spec, got {spec.provider!r}"
            )
        self.model_id = model_id
        self.spec = spec

    async def judge(
        self, prompt: str, *, run_id: str
    ) -> tuple[QueryAnalysis, Decimal, int, int]:
        """Send `prompt` and return (analysis, cost_usd, input_tokens, output_tokens).

        `run_id` is currently used only for log binding; included on the
        signature so the call site can pass it without ceremony.
        """
        keys = APIKeys()
        secret = keys.anthropic_api_key
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider="anthropic", status_code=401, detail="missing ANTHROPIC_API_KEY"
            )
        async with anthropic.AsyncAnthropic(api_key=secret.get_secret_value()) as client:
            try:
                response = await client.messages.create(
                    model=self.spec.api_model_id,
                    max_tokens=4096,
                    tools=[
                        {
                            "name": _TOOL_NAME,
                            "description": "Emit the structured analysis verdict.",
                            "input_schema": _judge_input_schema(),
                        }
                    ],
                    tool_choice={"type": "tool", "name": _TOOL_NAME},
                    messages=[{"role": "user", "content": prompt}],
                )
            except anthropic.AuthenticationError as e:
                raise ProviderAuthError(
                    provider="anthropic", status_code=401, detail=str(e)
                ) from e

        tool_block = self._find_tool_block(response)
        if tool_block is None:
            raise RuntimeError(
                f"Judge did not emit expected tool_use block (run_id={run_id}, "
                f"model={self.model_id})"
            )

        usage = response.usage
        input_tokens = int(getattr(usage, "input_tokens", 0))
        output_tokens = int(getattr(usage, "output_tokens", 0))
        cost = (
            Decimal(input_tokens) / Decimal(1_000_000) * self.spec.cost_input_per_mtok
            + Decimal(output_tokens) / Decimal(1_000_000) * self.spec.cost_output_per_mtok
        )

        data = dict(tool_block.input)
        data["judge_model"] = self.model_id
        data["judge_cost_usd"] = cost
        qa = QueryAnalysis.model_validate(data)
        return qa, cost, input_tokens, output_tokens

    @staticmethod
    def _find_tool_block(response: Any) -> Any | None:
        for block in response.content:
            if getattr(block, "type", None) == "tool_use" and (
                getattr(block, "name", None) == _TOOL_NAME
            ):
                return block
        return None


__all__ = ["JudgeClient"]
