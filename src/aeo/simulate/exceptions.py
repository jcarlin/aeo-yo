"""Exceptions for the simulate phase."""

from __future__ import annotations


class NoUsableLLMClientsError(Exception):
    """Raised at pre-flight when no configured model has a usable API key.

    Surfaces both the requested model IDs and the env vars that were missing
    so the operator can fix .env without re-running.
    """

    def __init__(self, *, configured: list[str], missing_env_vars: list[str]) -> None:
        self.configured = configured
        self.missing_env_vars = missing_env_vars
        super().__init__(
            "No usable LLM clients. "
            f"Configured: {', '.join(configured)}. "
            f"Missing env vars: {', '.join(missing_env_vars)}."
        )


class ProviderAuthError(Exception):
    """HTTP 401/403 from a provider; the retry layer must NOT retry these."""

    def __init__(self, *, provider: str, status_code: int, detail: str = "") -> None:
        self.provider = provider
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Auth failure ({provider}, HTTP {status_code}): {detail}")


class VerticalConfigError(Exception):
    """Vertical YAML config is missing, malformed, or references unknown placeholders."""

    def __init__(self, *, path: str, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Vertical config error at {path}: {reason}")


class BusinessNotFoundError(Exception):
    """`aeo simulate --domain X` was invoked but no prior crawl exists for X."""

    def __init__(self, *, domain: str) -> None:
        self.domain = domain
        super().__init__(
            f"No prior crawl found for domain {domain}. Run `aeo audit --url ...` first."
        )
