"""API-key entry helpers used by the sidebar.

The runtime cost of LLM calls means simulate runs fail fast if a provider
key is missing. Rather than force the user to drop to a shell and set
env vars, the UI offers a sidebar form that writes directly to
`os.environ`. The simulate clients re-read `APIKeys()` at every call,
so values set this way take effect immediately.

Keys live only in the running process. Restart Streamlit and they're
gone — by design, since persisting plaintext credentials to disk isn't
something this UI should be doing on the user's behalf.
"""

from __future__ import annotations

import os
from typing import Final

from pydantic import BaseModel, ConfigDict

PROVIDER_ENV_VARS: Final[dict[str, str]] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
    "google": "GOOGLE_API_KEY",
}


class ProviderKeyStatus(BaseModel):
    """Whether one provider has its API key set in the current process env."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    env_var: str
    is_set: bool


def list_provider_status() -> list[ProviderKeyStatus]:
    """One status row per known provider, ordered alphabetically by provider."""
    return [
        ProviderKeyStatus(
            provider=provider,
            env_var=env_var,
            is_set=bool(os.environ.get(env_var, "").strip()),
        )
        for provider, env_var in sorted(PROVIDER_ENV_VARS.items())
    ]


def set_provider_key(provider: str, value: str) -> None:
    """Write a key to the process env. Empty value clears the variable.

    Raises ValueError on an unknown provider — the UI only ever passes the
    keys it surfaced via `PROVIDER_ENV_VARS`, so an unknown provider here
    indicates a coding bug, not user input.
    """
    env_var = PROVIDER_ENV_VARS.get(provider)
    if env_var is None:
        raise ValueError(f"unknown provider: {provider!r}")
    stripped = value.strip()
    if stripped:
        os.environ[env_var] = stripped
    else:
        os.environ.pop(env_var, None)


def missing_providers() -> list[str]:
    """Providers whose env var is unset or empty. Used to gate the prompt banner."""
    return [s.provider for s in list_provider_status() if not s.is_set]


__all__ = [
    "PROVIDER_ENV_VARS",
    "ProviderKeyStatus",
    "list_provider_status",
    "missing_providers",
    "set_provider_key",
]
