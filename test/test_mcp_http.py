from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from typing import Any, Mapping

import pytest

from src.core.errors import CiteAgentError, InvalidArgument, NotFound, RateLimited, UpstreamError
from src.mcp_tools.http import (
    HttpClient,
    HttpResponse,
    _origin,
    _without_sensitive_headers,
    ensure_public_url,
    redact_url,
)
from src.mcp_tools.ratelimit import TokenBucket, retry_async
from src.utils import parse_retry_after


class FakeTransport:
    def __init__(self, response: HttpResponse) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int = 0,
    ) -> HttpResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
                "timeout_s": timeout_s,
                "max_bytes": max_bytes,
            }
        )
        return self.response


def _response(status: int, payload: Any = None, *, content: bytes | None = None) -> HttpResponse:
    body = content if content is not None else json.dumps(payload or {}).encode("utf-8")
    return HttpResponse(
        url="https://api.example.test/resource",
        status_code=status,
        headers={"content-type": "application/json"},
        content=body,
    )


@pytest.mark.anyio
async def test_get_json_success() -> None:
    transport = FakeTransport(_response(200, {"ok": True}))
    client = HttpClient(transport)
    payload, response = await client.get_json("https://api.example.test/resource", params={"q": "x"})
    assert payload == {"ok": True}
    assert response.status_code == 200
    assert transport.calls[0]["params"] == {"q": "x"}


@pytest.mark.anyio
async def test_error_status_mapping() -> None:
    client = HttpClient(FakeTransport(_response(404)))
    with pytest.raises(NotFound):
        await client.get_json("https://api.example.test/resource")

    client = HttpClient(FakeTransport(_response(429)))
    with pytest.raises(RateLimited):
        await client.get_json("https://api.example.test/resource")

    client = HttpClient(FakeTransport(_response(500)))
    with pytest.raises(UpstreamError):
        await client.get_json("https://api.example.test/resource")

    client = HttpClient(FakeTransport(_response(400)))
    with pytest.raises(CiteAgentError) as exc:
        await client.get_json("https://api.example.test/resource")
    assert exc.value.code.value == "UPSTREAM_ERROR"
    assert exc.value.retryable is False


@pytest.mark.anyio
async def test_size_limit() -> None:
    client = HttpClient(FakeTransport(_response(200, content=b"x" * 100)))
    with pytest.raises(UpstreamError):
        await client.get_json("https://api.example.test/resource", max_bytes=10)


def test_invalid_port_is_rejected_cleanly() -> None:
    with pytest.raises(InvalidArgument):
        _origin("https://api.example.test:bad/resource")
    assert (
        redact_url("https://api.example.test:bad/resource?api_key=secret")
        == "<invalid-url>"
    )


@pytest.mark.anyio
async def test_invalid_port_is_rejected_before_dns() -> None:
    with pytest.raises(InvalidArgument):
        await ensure_public_url("https://api.example.test:bad/resource")


def test_retry_after_accepts_http_date() -> None:
    when = datetime.now(timezone.utc) + timedelta(seconds=30)
    seconds = parse_retry_after(format_datetime(when, usegmt=True))

    assert seconds is not None
    assert 25 <= seconds <= 35
    assert parse_retry_after("not-a-date") is None


@pytest.mark.anyio
async def test_rate_limit_parses_http_date_retry_after() -> None:
    when = datetime.now(timezone.utc) + timedelta(seconds=30)
    response = HttpResponse(
        url="https://api.example.test/resource",
        status_code=429,
        headers={
            "content-type": "application/json",
            "retry-after": format_datetime(when, usegmt=True),
        },
        content=b"{}",
    )
    client = HttpClient(FakeTransport(response))

    with pytest.raises(RateLimited) as exc:
        await client.get_json("https://api.example.test/resource")

    assert exc.value.retry_after_s is not None
    assert 25 <= exc.value.retry_after_s <= 35


@pytest.mark.anyio
async def test_retry_after_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("src.mcp_tools.ratelimit.asyncio.sleep", fake_sleep)

    async def always_limited() -> str:
        raise RateLimited("429", retry_after_s=10**9)

    with pytest.raises(RateLimited):
        await retry_async(
            always_limited,
            attempts=2,
            base_delay_s=0.001,
            max_delay_s=0.5,
        )
    assert delays
    assert max(delays) <= 0.5


def test_redirect_header_stripping() -> None:
    filtered = _without_sensitive_headers(
        {
            "Accept": "application/json",
            "x-api-key": "secret",
            "Authorization": "Bearer secret",
            "Cookie": "session=1",
            "User-Agent": "citeAgent/0.1.0",
        }
    )
    assert filtered == {
        "Accept": "application/json",
        "User-Agent": "citeAgent/0.1.0",
    }


@pytest.mark.anyio
async def test_retry_async_honors_retry_after() -> None:
    attempts = 0

    async def flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RateLimited("429", retry_after_s=0.001)
        return "ok"

    result = await retry_async(
        flaky,
        attempts=3,
        base_delay_s=0.001,
        max_delay_s=0.002,
    )
    assert result == "ok"
    assert attempts == 3


@pytest.mark.anyio
async def test_token_bucket_acquires() -> None:
    bucket = TokenBucket(1000.0, capacity=1.0)
    await bucket.acquire()
    await bucket.acquire()


def test_redact_url() -> None:
    redacted = redact_url("https://api.example.test/x?api_key=secret&q=1&token=abc")
    assert "secret" not in redacted
    assert "abc" not in redacted
    assert "q=1" in redacted


@pytest.mark.anyio
async def test_public_url_rejects_private_and_bad_scheme() -> None:
    with pytest.raises(InvalidArgument):
        await ensure_public_url("http://127.0.0.1/secret")
    with pytest.raises(InvalidArgument):
        await ensure_public_url("http://localhost/secret")
    with pytest.raises(InvalidArgument):
        await ensure_public_url("http://100.64.0.1/secret")
    with pytest.raises(InvalidArgument):
        await ensure_public_url("ftp://example.com/file")
    with pytest.raises(InvalidArgument):
        await ensure_public_url("https://user:pass@example.com/file")
