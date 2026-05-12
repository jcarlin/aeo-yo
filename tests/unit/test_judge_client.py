"""Anthropic-backed JudgeClient with structured (tool_use) output."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from aeo.simulate.models.judge import JudgeClient
from aeo.simulate.models_config import ModelSpec


_JUDGE_TOOL_INPUT = {
    "appeared": True,
    "appearance_confidence": 0.9,
    "rank": 1,
    "citation_type": "named_in_prose",
    "context_snippet": "Acme Plumbing is a top-rated plumber.",
    "context_accuracy": "accurate",
    "sentiment": "positive",
    "competitors_mentioned": [
        {
            "name": "Joe's Plumbing",
            "url": None,
            "rank": 2,
            "context_snippet": "Joe's also serves Denver",
        }
    ],
    "hallucinations": [],
    "judge_reasoning": "The response names Acme Plumbing first and links to their site.",
}


def _spec() -> ModelSpec:
    return ModelSpec(
        provider="anthropic",
        api_model_id="claude-sonnet-4-6",
        cost_input_per_mtok=Decimal("3.00"),
        cost_output_per_mtok=Decimal("15.00"),
        grounding="web_search",
    )


def _stub_anthropic_response(tool_input: dict, input_tokens: int, output_tokens: int):
    """Build a MagicMock that mimics `anthropic.types.Message` enough for the parser."""
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "emit_query_analysis"
    tool_block.input = tool_input

    usage = MagicMock()
    usage.input_tokens = input_tokens
    usage.output_tokens = output_tokens

    message = MagicMock()
    message.content = [tool_block]
    message.usage = usage
    return message


def _async_ctx_client(mock_client: MagicMock) -> MagicMock:
    """Wrap `mock_client` so `async with anthropic.AsyncAnthropic(...) as c` works.

    MagicMock auto-attrs don't implement the async context-manager protocol —
    we have to wire __aenter__ (returns the inner client) and __aexit__
    (no-op coroutine) manually. AsyncMock returns coroutines from these,
    which is exactly what `async with` expects.
    """
    wrapper = MagicMock()
    wrapper.__aenter__ = AsyncMock(return_value=mock_client)
    wrapper.__aexit__ = AsyncMock(return_value=None)
    return wrapper


@pytest.fixture
def patched_anthropic(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Replace `anthropic.AsyncAnthropic` so no real HTTP fires."""
    mock_messages = MagicMock()
    mock_messages.create = AsyncMock(
        return_value=_stub_anthropic_response(_JUDGE_TOOL_INPUT, 1000, 200)
    )
    mock_client = MagicMock()
    mock_client.messages = mock_messages

    def _factory(api_key: str) -> MagicMock:
        return _async_ctx_client(mock_client)

    monkeypatch.setattr("aeo.simulate.models.judge.anthropic.AsyncAnthropic", _factory)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    return mock_messages.create


@pytest.mark.asyncio
async def test_judge_returns_parsed_query_analysis(patched_anthropic: AsyncMock) -> None:
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=_spec())
    qa, cost, in_tok, out_tok = await client.judge("dummy prompt", run_id="r1")

    assert qa.appeared is True
    assert qa.appearance_confidence == 0.9
    assert qa.judge_model == "claude-sonnet-4-6"
    assert len(qa.competitors_mentioned) == 1
    assert qa.competitors_mentioned[0].name == "Joe's Plumbing"

    # Cost = 1000 * 3/1M + 200 * 15/1M = 0.003 + 0.003 = 0.006
    assert cost == Decimal("0.006")
    assert in_tok == 1000
    assert out_tok == 200
    assert qa.judge_cost_usd == Decimal("0.006")


@pytest.mark.asyncio
async def test_judge_propagates_run_id_unused_for_now(
    patched_anthropic: AsyncMock,
) -> None:
    """run_id is accepted (for log binding) but isn't an HTTP param."""
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=_spec())
    qa, _, _, _ = await client.judge("dummy prompt", run_id="r1")
    assert qa.appeared is True


@pytest.mark.asyncio
async def test_judge_raises_when_no_tool_use_block(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the LLM ignores tool_choice and just emits prose, fail loudly — not silently."""
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = "Sure, here's my analysis..."
    usage = MagicMock(input_tokens=50, output_tokens=50)
    message = MagicMock()
    message.content = [text_block]
    message.usage = usage

    mock_client = MagicMock()
    mock_client.messages.create = AsyncMock(return_value=message)
    monkeypatch.setattr(
        "aeo.simulate.models.judge.anthropic.AsyncAnthropic",
        lambda api_key: _async_ctx_client(mock_client),
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    client = JudgeClient(model_id="claude-sonnet-4-6", spec=_spec())
    with pytest.raises(RuntimeError, match="tool_use"):
        await client.judge("dummy prompt", run_id="r1")


@pytest.mark.asyncio
async def test_judge_missing_api_key_raises_provider_auth_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from aeo.simulate.exceptions import ProviderAuthError

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = JudgeClient(model_id="claude-sonnet-4-6", spec=_spec())
    with pytest.raises(ProviderAuthError):
        await client.judge("dummy prompt", run_id="r1")
