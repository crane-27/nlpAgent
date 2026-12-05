"""Async rate limiting, retry and circuit-breaker helpers."""

from __future__ import annotations

import asyncio
import random
import time
from typing import Awaitable, Callable, TypeVar

from ..core.errors import RateLimited, RequestTimeout, UpstreamError

T = TypeVar("T")


class TokenBucket:
    """A small async token bucket.

    ``rate`` is tokens per second and ``capacity`` is the burst size.  The
    limiter deliberately serializes waiters so a provider sees a stable rate.
    """

    def __init__(self, rate: float, *, capacity: float = 1.0) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        self.rate = float(rate)
        self.capacity = max(1.0, float(capacity))
        self._tokens = self.capacity
        self._updated = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: float = 1.0) -> None:
        need = max(0.0, float(tokens))
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = max(0.0, now - self._updated)
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
                self._updated = now
                if self._tokens >= need:
                    self._tokens -= need
                    return
                wait = (need - self._tokens) / self.rate
            await asyncio.sleep(max(0.001, wait))


class MinIntervalLimiter:
    """Enforce a minimum interval between the starts of consecutive requests."""

    def __init__(self, interval_s: float) -> None:
        self.interval_s = max(0.0, float(interval_s))
        self._next_at = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            scheduled = max(now, self._next_at)
            self._next_at = scheduled + self.interval_s
            wait = scheduled - now
        if wait > 0:
            await asyncio.sleep(wait)


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int = 5, recovery_s: float = 60.0) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_s = max(0.0, float(recovery_s))
        self._failures = 0
        self._opened_at: float | None = None
        self._lock = asyncio.Lock()

    async def allow(self) -> bool:
        async with self._lock:
            if self._opened_at is None:
                return True
            if time.monotonic() - self._opened_at >= self.recovery_s:
                self._opened_at = None
                self._failures = 0
                return True
            return False

    async def record_success(self) -> None:
        async with self._lock:
            self._failures = 0
            self._opened_at = None

    async def record_failure(self) -> None:
        async with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold and self._opened_at is None:
                self._opened_at = time.monotonic()


async def retry_async(
    fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    base_delay_s: float = 1.0,
    max_delay_s: float = 8.0,
    retry_on: tuple[type[BaseException], ...] = (RateLimited, UpstreamError, RequestTimeout),
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Retry a callable with exponential backoff and jitter.

    ``retry_after_s`` from a rate-limit error is honored as the lower bound.
    Only the frozen retryable error classes are retried by default.
    """

    total = max(1, int(attempts))
    for attempt in range(1, total + 1):
        try:
            return await fn()
        except retry_on as exc:
            if not getattr(exc, "retryable", True):
                raise
            if attempt >= total:
                raise
            delay = min(max_delay_s, base_delay_s * (2 ** (attempt - 1)))
            retry_after = getattr(exc, "retry_after_s", None)
            if retry_after is not None:
                # Honor the server hint, but never let a malicious/buggy header
                # put the process to sleep for hours or years.
                delay = min(max_delay_s, max(delay, float(retry_after)))
            delay += random.uniform(0.0, min(0.25, delay * 0.25))
            delay = min(max_delay_s, delay)
            if on_retry is not None:
                on_retry(attempt, exc, delay)
            await asyncio.sleep(delay)
    raise RuntimeError("retry loop exhausted")  # pragma: no cover
