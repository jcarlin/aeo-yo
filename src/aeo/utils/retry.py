"""Retry helpers — tenacity wrappers shared across modules.

PRD §13: exponential backoff (2s → 60s), max 3 attempts. Auth errors fail fast.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import httpx
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)


def is_auth_error(exc: BaseException) -> bool:
    """True if `exc` is an HTTP 401/403 — never retry these."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (401, 403)
    return False


def is_retryable(exc: BaseException) -> bool:
    """True if `exc` is a transient HTTP/network error worth retrying."""
    if is_auth_error(exc):
        return False
    if isinstance(exc, httpx.HTTPStatusError):
        # 5xx and 429 retry; 4xx (other than 429) does not.
        status = exc.response.status_code
        return status >= 500 or status == 429
    return isinstance(exc, (httpx.ConnectError, httpx.ReadTimeout, httpx.PoolTimeout))


async def with_retries[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 3,
    wait_min_seconds: float = 2.0,
    wait_max_seconds: float = 60.0,
) -> T:
    """Run an async operation with exponential backoff retries.

    Raises the underlying exception if all attempts fail.
    Auth errors (401/403) are never retried.
    """
    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=1, min=wait_min_seconds, max=wait_max_seconds),
            retry=retry_if_exception(is_retryable),
            reraise=True,
        ):
            with attempt:
                return await operation()
    except RetryError as exc:  # pragma: no cover - reraise=True should prevent this
        raise exc.reraise() from exc
    raise RuntimeError("unreachable: AsyncRetrying with reraise=True should always return or raise")
