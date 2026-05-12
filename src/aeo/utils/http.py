"""Shared httpx clients.

PRD §15 invariant 4: all HTTP outside this module is forbidden. Module-level
clients are reused so connection pools are shared.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from aeo.config import settings

_DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)


def _user_agent() -> str:
    return settings.crawl.user_agent


def sync_client(timeout: httpx.Timeout | None = None) -> httpx.Client:
    """Synchronous httpx client with shared defaults."""
    return httpx.Client(
        timeout=timeout or _DEFAULT_TIMEOUT,
        headers={"User-Agent": _user_agent()},
        follow_redirects=True,
    )


def async_client(timeout: httpx.Timeout | None = None) -> httpx.AsyncClient:
    """Async httpx client with shared defaults."""
    return httpx.AsyncClient(
        timeout=timeout or _DEFAULT_TIMEOUT,
        headers={"User-Agent": _user_agent()},
        follow_redirects=True,
    )


@asynccontextmanager
async def async_session() -> AsyncIterator[httpx.AsyncClient]:
    """Async context manager. Use within `async with`."""
    client = async_client()
    try:
        yield client
    finally:
        await client.aclose()
