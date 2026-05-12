"""Provider-specific LLM clients.

Each concrete client inherits from `ModelClient`, validates its credentials
at construction time, and converts a `Query` into a fully-populated
`ModelResponse` with citations, cost, and a snapshot blob on disk.

`build_clients` is the factory used by the runner: it instantiates only
the requested model IDs whose keys are present, skipping (or raising on)
the rest depending on `skip_missing`.
"""

from __future__ import annotations

from aeo.config import APIKeys
from aeo.observe.logging import get_logger
from aeo.simulate.exceptions import NoUsableLLMClientsError, ProviderAuthError
from aeo.simulate.models.anthropic import AnthropicClient
from aeo.simulate.models.base import ModelClient
from aeo.simulate.models.gemini import GeminiClient
from aeo.simulate.models.openai import OpenAIClient
from aeo.simulate.models.perplexity import PerplexityClient
from aeo.simulate.models_config import ModelSpec

log = get_logger(__name__)

_CLIENT_BY_PROVIDER: dict[str, type[ModelClient]] = {
    "anthropic": AnthropicClient,
    "openai": OpenAIClient,
    "perplexity": PerplexityClient,
    "google": GeminiClient,
}


def build_clients(
    models_config: dict[str, ModelSpec],
    *,
    requested_ids: list[str],
    api_keys: APIKeys,
    skip_missing: bool = True,
) -> list[ModelClient]:
    """Build provider clients for a list of model IDs.

    Models with missing keys are skipped (or raise `ProviderAuthError`
    if `skip_missing=False`). Unknown model IDs are logged and skipped.
    Raises `NoUsableLLMClientsError` if zero clients survive.
    """
    clients: list[ModelClient] = []
    missing_env: list[str] = []
    for mid in requested_ids:
        spec = models_config.get(mid)
        if spec is None:
            log.warning("model_unknown_skipped", model_id=mid)
            continue
        cls = _CLIENT_BY_PROVIDER[spec.provider]
        client = cls(model_id=mid, spec=spec)
        try:
            client.validate_credentials(api_keys)
        except ProviderAuthError as e:
            if not skip_missing:
                raise
            missing_env.append(client.env_var)
            log.warning(
                "model_skipped_missing_key",
                model_id=mid,
                env_var=client.env_var,
                detail=e.detail,
            )
            continue
        clients.append(client)
    if not clients:
        raise NoUsableLLMClientsError(
            configured=requested_ids,
            missing_env_vars=sorted(set(missing_env)),
        )
    return clients


__all__ = [
    "AnthropicClient",
    "GeminiClient",
    "ModelClient",
    "OpenAIClient",
    "PerplexityClient",
    "build_clients",
]
