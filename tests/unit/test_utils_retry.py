"""Tests for retry semantics."""

from __future__ import annotations

import httpx
import pytest

from aeo.utils.retry import is_auth_error, is_retryable, with_retries


def _http_status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://example.com")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("err", request=request, response=response)


def test_auth_errors_not_retryable() -> None:
    assert is_auth_error(_http_status_error(401))
    assert is_auth_error(_http_status_error(403))
    assert not is_retryable(_http_status_error(401))
    assert not is_retryable(_http_status_error(403))


def test_5xx_and_429_retryable() -> None:
    assert is_retryable(_http_status_error(500))
    assert is_retryable(_http_status_error(502))
    assert is_retryable(_http_status_error(429))


def test_404_not_retryable() -> None:
    assert not is_retryable(_http_status_error(404))


def test_connect_error_retryable() -> None:
    assert is_retryable(httpx.ConnectError("nope"))


async def test_with_retries_succeeds_after_transient_error() -> None:
    calls = {"n": 0}

    async def op() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise httpx.ConnectError("transient")
        return "ok"

    result = await with_retries(op, max_attempts=3, wait_min_seconds=0, wait_max_seconds=0)
    assert result == "ok"
    assert calls["n"] == 2


async def test_with_retries_fail_fast_on_auth() -> None:
    calls = {"n": 0}

    async def op() -> str:
        calls["n"] += 1
        raise _http_status_error(401)

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        await with_retries(op, max_attempts=5, wait_min_seconds=0, wait_max_seconds=0)
    assert exc_info.value.response.status_code == 401
    assert calls["n"] == 1  # never retried
