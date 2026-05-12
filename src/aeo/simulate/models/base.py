"""Abstract base class for LLM clients."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from aeo.config import APIKeys
from aeo.simulate.exceptions import ProviderAuthError
from aeo.simulate.models_config import ModelSpec, Provider
from aeo.types.simulate import ModelResponse, Query


class ModelClient(ABC):
    """One instance per (provider, model_id).

    Subclasses set `provider` and `env_var` class vars. `validate_credentials`
    is called before any HTTP traffic; `query` performs one grounded call
    and returns a fully-populated `ModelResponse` (including a snapshot
    blob written to disk before the response is returned).
    """

    provider: ClassVar[Provider]
    env_var: ClassVar[str]

    def __init__(self, *, model_id: str, spec: ModelSpec) -> None:
        if spec.provider != self.provider:
            raise ValueError(
                f"Spec provider {spec.provider!r} does not match client {self.provider!r}"
            )
        self.model_id = model_id
        self.spec = spec

    def validate_credentials(self, api_keys: APIKeys) -> None:
        """Raise ProviderAuthError if this client's API key is absent."""
        secret = getattr(api_keys, self.env_var.lower(), None)
        if secret is None or not secret.get_secret_value():
            raise ProviderAuthError(
                provider=self.provider,
                status_code=401,
                detail=f"missing {self.env_var}",
            )

    @abstractmethod
    async def query(self, query: Query, *, run_id: str) -> ModelResponse:
        """Run one query through the provider with grounding."""
        ...
