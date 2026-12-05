"""HTTP transport with size limits, SSRF checks and provider error mapping."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from dataclasses import dataclass
from typing import Any, Mapping, Protocol
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from ..core.errors import (
    CiteAgentError,
    ErrorCode,
    InvalidArgument,
    NotFound,
    RateLimited,
    RequestTimeout,
    UpstreamError,
)
from ..utils import parse_retry_after

try:  # ``httpx2`` is the package used by openai in this environment.
    import httpx2 as _httpx
except ImportError:  # pragma: no cover - fallback for a standard httpx install
    try:
        import httpx as _httpx  # type: ignore[no-redef]
    except ImportError:  # pragma: no cover
        _httpx = None  # type: ignore[assignment]

DEFAULT_USER_AGENT = "citeAgent/0.1.0"
DEFAULT_TIMEOUT_S = 30.0
MAX_JSON_BYTES = 10 * 1024 * 1024
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
MAX_REDIRECTS = 3


@dataclass(frozen=True)
class HttpResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    content: bytes

    @property
    def text(self) -> str:
        try:
            return self.content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UpstreamError("response is not valid UTF-8") from exc

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as exc:
            raise UpstreamError(f"response is not valid JSON: {exc}") from exc


class HttpTransport(Protocol):
    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int = MAX_JSON_BYTES,
    ) -> HttpResponse: ...  # pragma: no cover


async def ensure_public_url(
    url: str,
    *,
    allow_loopback: bool = False,
    dns_timeout_s: float = 5.0,
) -> None:
    """Reject non-HTTP schemes, credentials and private/link-local targets.

    ``allow_loopback`` is a development-only switch for a local academic API
    mock; it permits loopback addresses and nothing else.  DNS resolution is
    bounded because some networks blackhole resolution instead of failing
    quickly.
    """

    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise InvalidArgument(f"invalid URL: {url!r}") from exc
    if parsed.scheme not in {"http", "https"}:
        raise InvalidArgument("only http/https URLs are allowed", details={"scheme": parsed.scheme})
    if parsed.username or parsed.password:
        raise InvalidArgument("URLs with embedded credentials are not allowed")
    host = parsed.hostname
    if not host:
        raise InvalidArgument("URL must include a hostname")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise InvalidArgument(f"invalid URL port: {url!r}") from exc
    try:
        infos = await asyncio.wait_for(
            asyncio.to_thread(
                socket.getaddrinfo, host, port, socket.AF_UNSPEC, socket.SOCK_STREAM
            ),
            timeout=max(0.5, float(dns_timeout_s)),
        )
    except asyncio.TimeoutError as exc:
        raise RequestTimeout(f"DNS resolution timed out for {host}") from exc
    except OSError as exc:
        raise UpstreamError(f"DNS resolution failed for {host}: {exc}") from exc
    addresses: set[str] = set()
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.add(address)
    if not addresses:
        raise UpstreamError(f"DNS resolution returned no addresses for {host}")
    for address in addresses:
        try:
            # IPv6 scoped addresses (fe80::1%eth0) are link-local; strip the
            # zone id before classification so they cannot slip through.
            ip = ipaddress.ip_address(address.split("%", 1)[0])
        except ValueError:
            continue
        if allow_loopback and ip.is_loopback:
            continue
        # ``is_global`` also covers shared/CGNAT (100.64.0.0/10), benchmark,
        # documentation and other non-routable ranges that ``is_private`` does
        # not classify as private.
        if not ip.is_global:
            raise InvalidArgument(
                "refusing to connect to a non-public address",
                details={"host": host, "address": address},
            )


_SENSITIVE_HEADERS = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "x-api-key",
        "api-key",
        "x-auth-token",
    }
)


def _origin(url: str) -> tuple[str, str, int]:
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        return parts.scheme.lower(), (parts.hostname or "").lower(), port
    except ValueError as exc:
        raise InvalidArgument(f"invalid URL: {redact_url(url)!r}") from exc


def _without_sensitive_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {
        key: value
        for key, value in headers.items()
        if str(key).strip().lower() not in _SENSITIVE_HEADERS
    }


def redact_url(url: str) -> str:
    """Remove query credentials before a URL reaches an error/log payload."""

    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid-url>"
    try:
        hostname = parts.hostname or ""
        port = parts.port
    except ValueError:
        return "<invalid-url>"
    query = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lowered = key.lower()
        if any(token in lowered for token in ("key", "token", "secret", "password", "authorization")):
            query.append((key, "***REDACTED***"))
        else:
            query.append((key, value))
    netloc = hostname
    if port:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, urlencode(query), parts.fragment))


class HttpxTransport:
    def __init__(
        self,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_redirects: int = MAX_REDIRECTS,
        allow_loopback: bool = False,
        dns_timeout_s: float = 5.0,
    ) -> None:
        self.timeout_s = max(0.1, float(timeout_s))
        self.max_redirects = max(0, int(max_redirects))
        self.allow_loopback = bool(allow_loopback)
        self.dns_timeout_s = max(0.5, float(dns_timeout_s))

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int = MAX_JSON_BYTES,
    ) -> HttpResponse:
        if _httpx is None:  # pragma: no cover - environment issue
            raise UpstreamError("no HTTP client is available (httpx2/httpx not installed)")
        current_url = url
        current_params = dict(params or {})
        request_headers = dict(headers or {})
        request_headers.setdefault("User-Agent", DEFAULT_USER_AGENT)
        timeout = max(0.1, float(timeout_s or self.timeout_s))
        client = _httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        try:
            for redirect_count in range(self.max_redirects + 1):
                await ensure_public_url(
                    current_url,
                    allow_loopback=self.allow_loopback,
                    dns_timeout_s=self.dns_timeout_s,
                )
                async with client.stream(
                    method,
                    current_url,
                    params=current_params,
                    headers=request_headers,
                ) as response:
                    status = int(response.status_code)
                    response_headers = {
                        str(key).lower(): str(value) for key, value in response.headers.items()
                    }
                    if status in {301, 302, 303, 307, 308}:
                        location = response_headers.get("location")
                        if not location:
                            raise UpstreamError(
                                "upstream redirect has no Location header",
                                details={"status": status, "url": redact_url(current_url)},
                            )
                        if redirect_count >= self.max_redirects:
                            raise UpstreamError(
                                "too many upstream redirects",
                                details={"url": redact_url(current_url)},
                            )
                        next_url = urljoin(str(response.url), location)
                        if _origin(next_url) != _origin(current_url):
                            # Never forward credentials to a different origin.
                            request_headers = _without_sensitive_headers(
                                request_headers
                            )
                        current_url = next_url
                        current_params = {}
                        continue

                    length = response_headers.get("content-length")
                    if length is not None:
                        try:
                            if int(length) > max_bytes:
                                raise UpstreamError(
                                    "response exceeds the configured size limit",
                                    details={"content_length": int(length), "max_bytes": max_bytes},
                                )
                        except ValueError:
                            pass
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            raise UpstreamError(
                                "response exceeds the configured size limit",
                                details={"max_bytes": max_bytes},
                            )
                        chunks.append(chunk)
                    return HttpResponse(
                        url=str(response.url),
                        status_code=status,
                        headers=response_headers,
                        content=b"".join(chunks),
                    )
            raise UpstreamError("redirect loop exhausted")  # pragma: no cover
        except _httpx.TimeoutException as exc:  # type: ignore[union-attr]
            raise RequestTimeout(f"HTTP request timed out: {redact_url(url)}") from exc
        except _httpx.RequestError as exc:  # type: ignore[union-attr]
            raise UpstreamError(
                f"HTTP request failed: {type(exc).__name__}",
                details={"url": redact_url(url)},
            ) from exc
        finally:
            await client.aclose()


def _retry_after(headers: Mapping[str, str]) -> float | None:
    return parse_retry_after(headers.get("retry-after"))


class HttpClient:
    def __init__(
        self,
        transport: HttpTransport | None = None,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_json_bytes: int = MAX_JSON_BYTES,
        max_download_bytes: int = MAX_DOWNLOAD_BYTES,
    ) -> None:
        self.transport = transport or HttpxTransport(timeout_s=timeout_s)
        self.timeout_s = max(0.1, float(timeout_s))
        self.max_json_bytes = max(1024, int(max_json_bytes))
        self.max_download_bytes = max(1024, int(max_download_bytes))

    @staticmethod
    def _raise_for_status(response: HttpResponse) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        if status == 404:
            raise NotFound(
                "upstream resource not found",
                details={"url": redact_url(response.url), "status": status},
            )
        if status == 429:
            raise RateLimited(
                "upstream rate limit exceeded",
                retry_after_s=_retry_after(response.headers),
                details={"url": redact_url(response.url), "status": status},
            )
        if status >= 500:
            raise UpstreamError(
                "upstream server error",
                details={"url": redact_url(response.url), "status": status},
            )
        raise UpstreamError(
            "upstream rejected the request",
            retryable=False,
            details={"url": redact_url(response.url), "status": status},
        )

    async def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int | None = None,
    ) -> tuple[Any, HttpResponse]:
        limit = max_bytes or self.max_json_bytes
        response = await self.transport.request(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_s=timeout_s or self.timeout_s,
            max_bytes=limit,
        )
        if len(response.content) > limit:
            raise UpstreamError(
                "response exceeds the configured size limit",
                details={"bytes": len(response.content), "max_bytes": limit},
            )
        self._raise_for_status(response)
        return response.json(), response

    async def get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int | None = None,
    ) -> tuple[bytes, HttpResponse]:
        limit = max_bytes or self.max_download_bytes
        response = await self.transport.request(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_s=timeout_s or self.timeout_s,
            max_bytes=limit,
        )
        if len(response.content) > limit:
            raise UpstreamError(
                "response exceeds the configured size limit",
                details={"bytes": len(response.content), "max_bytes": limit},
            )
        self._raise_for_status(response)
        return response.content, response


def params_hash(params: Mapping[str, Any] | None) -> str:
    from ..utils import sha256_text

    text = json.dumps(
        {str(key): value for key, value in (params or {}).items()},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256_text(text)
