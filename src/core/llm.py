"""OpenAI-compatible LLM client.

The user-facing identity is fixed:
* `User-Agent: citeAgent/0.1.0`
* `x-opencode-session: <session_id>`

`base_url`, model, API-key env name and extra headers come from config.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any, Mapping

import openai
from openai import AsyncOpenAI

from .budget import BudgetTracker
from ..config import LLMConfig
from .errors import (
    ErrorCode,
    InternalError,
    InvalidArgument,
    LLMError,
    RateLimited,
    RequestTimeout,
    UpstreamError,
)
from ..utils import json_dumps, parse_retry_after

USER_AGENT = "citeAgent/0.1.0"
SESSION_HEADER = "x-opencode-session"
LOG_SAFE_HEADERS = {"user-agent", SESSION_HEADER, "content-type", "accept"}


@dataclass
class LLMResult:
    response: Any
    duration_ms: int
    request: dict[str, Any]
    headers: dict[str, str]
    reasoning_mode: str


def sanitize_headers(headers: Mapping[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in headers.items():
        lower = key.lower()
        if lower in LOG_SAFE_HEADERS:
            out[lower] = value
    return out


def response_to_dict(response: Any) -> dict[str, Any]:
    if hasattr(response, "model_dump"):
        return response.model_dump(mode="json")
    if isinstance(response, Mapping):
        return copy.deepcopy(dict(response))
    raise InternalError(f"cannot serialize LLM response of type {type(response).__name__}")


def response_usage_tokens(response: Any) -> int:
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0
    total = getattr(usage, "total_tokens", None)
    if total is not None:
        return int(total)
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    return prompt + completion


class LLMClient:
    def __init__(
        self,
        config: LLMConfig,
        *,
        client: Any | None = None,
        budget: BudgetTracker | None = None,
        session_id: str | None = None,
        reasoning_mode: str | None = None,
    ) -> None:
        self.config = config
        self.budget = budget
        self._session_id = session_id
        self.reasoning_mode = reasoning_mode or config.reasoning_replay
        self._reasoning_effort_unsupported = False
        self._temperature_unsupported = False
        if client is not None:
            self._client = client
        else:
            config.require_ready()
            default_headers = dict(config.default_headers)
            # The public identity is fixed, regardless of config content.
            default_headers["User-Agent"] = USER_AGENT
            self._client = AsyncOpenAI(
                api_key=config.resolve_api_key(),
                base_url=config.base_url,
                default_headers=default_headers,
                timeout=config.timeout_s,
                max_retries=config.max_retries,
            )

    @property
    def session_id(self) -> str | None:
        return self._session_id

    def bind_session(self, session_id: str) -> "LLMClient":
        if not session_id:
            raise InvalidArgument("session_id must not be empty")
        self._session_id = session_id
        return self

    def _request_headers(self, extra_headers: Mapping[str, str] | None = None) -> dict[str, str]:
        headers = dict(self.config.request_headers)
        if extra_headers:
            headers.update(extra_headers)
        # Fixed identity and session binding always win over config.
        headers["User-Agent"] = USER_AGENT
        if not self._session_id:
            raise InvalidArgument("LLMClient is not bound to a session")
        headers[SESSION_HEADER] = self._session_id
        return headers

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = "auto",
        triage: bool = False,
        extra_headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
    ) -> LLMResult:
        if self.budget is not None:
            self.budget.check_llm_call(triage=triage)

        headers = self._request_headers(extra_headers)
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "extra_headers": headers,
        }
        if self.config.temperature is not None and not self._temperature_unsupported:
            kwargs["temperature"] = self.config.temperature
        if self.config.max_completion_tokens is not None:
            kwargs["max_completion_tokens"] = self.config.max_completion_tokens
        active_effort = (
            self.config.reasoning_effort
            if not self._reasoning_effort_unsupported
            else None
        )
        if active_effort is not None:
            kwargs["reasoning_effort"] = active_effort
        if tools:
            kwargs["tools"] = tools
            if tool_choice is not None:
                kwargs["tool_choice"] = tool_choice
        if timeout_s is not None:
            kwargs["timeout"] = timeout_s

        request_log = {
            "model": self.config.model,
            "messages": copy.deepcopy(messages),
            "tools": copy.deepcopy(tools) if tools else None,
            "tool_choice": tool_choice if tools else None,
            "temperature": kwargs.get("temperature"),
            "max_completion_tokens": self.config.max_completion_tokens,
            "reasoning_mode": self.reasoning_mode,
            "reasoning_effort": active_effort,
        }

        started = time.monotonic()
        response = None
        for _attempt in range(3):
            try:
                response = await self._client.chat.completions.create(**kwargs)
                break
            except openai.BadRequestError as exc:
                msg = str(exc).lower()
                if "reasoning_effort" in kwargs and "reasoning_effort" in msg:
                    if kwargs["reasoning_effort"] == "xhigh":
                        kwargs["reasoning_effort"] = "high"
                        request_log["reasoning_effort"] = "high"
                        continue
                    self._reasoning_effort_unsupported = True
                    kwargs.pop("reasoning_effort", None)
                    request_log["reasoning_effort"] = None
                    continue
                if "temperature" in kwargs and "temperature" in msg:
                    self._temperature_unsupported = True
                    kwargs.pop("temperature", None)
                    request_log["temperature"] = None
                    continue
                raise self._map_exception(exc) from exc
            except Exception as exc:  # noqa: BLE001 - mapped to the frozen error table
                raise self._map_exception(exc) from exc
        if response is None:
            raise LLMError.from_code(ErrorCode.INVALID_ARGUMENT, "LLM rejected the request after parameter fallback")
        duration_ms = int((time.monotonic() - started) * 1000)

        if self.budget is not None:
            self.budget.record_llm_call(total_tokens=response_usage_tokens(response), triage=triage)

        return LLMResult(
            response=response,
            duration_ms=duration_ms,
            request=request_log,
            headers=sanitize_headers(headers),
            reasoning_mode=self.reasoning_mode,
        )

    @staticmethod
    def _map_exception(exc: Exception) -> LLMError:
        message = str(exc)
        if isinstance(exc, openai.APITimeoutError):
            return LLMError.from_code(ErrorCode.TIMEOUT, f"LLM request timed out: {message}")
        if isinstance(exc, openai.RateLimitError):
            retry_after = None
            response = getattr(exc, "response", None)
            if response is not None:
                raw = response.headers.get("retry-after")
                if raw:
                    retry_after = parse_retry_after(raw)
            return LLMError.from_code(
                ErrorCode.RATE_LIMITED,
                f"LLM rate limited: {message}",
                retryable=True,
                retry_after_s=retry_after,
            )
        if isinstance(exc, openai.APIConnectionError):
            return LLMError.from_code(ErrorCode.UPSTREAM_ERROR, f"LLM connection failed: {message}")
        if isinstance(exc, openai.AuthenticationError):
            return LLMError.from_code(ErrorCode.INVALID_ARGUMENT, f"LLM authentication failed: {message}")
        if isinstance(exc, openai.BadRequestError):
            body = getattr(exc, "body", None)
            details = {"status_code": getattr(exc, "status_code", None)}
            if body is not None:
                details["body"] = body
            return LLMError.from_code(
                ErrorCode.INVALID_ARGUMENT,
                f"LLM rejected the request: {message}",
                details=details,
            )
        if isinstance(exc, openai.InternalServerError):
            return LLMError.from_code(ErrorCode.UPSTREAM_ERROR, f"LLM upstream error: {message}")
        if isinstance(exc, openai.APIStatusError):
            status = getattr(exc, "status_code", None)
            if status == 429:
                return LLMError.from_code(ErrorCode.RATE_LIMITED, f"LLM rate limited: {message}", retryable=True)
            if isinstance(status, int) and status >= 500:
                return LLMError.from_code(ErrorCode.UPSTREAM_ERROR, f"LLM upstream error: {message}")
            return LLMError.from_code(ErrorCode.INVALID_ARGUMENT, f"LLM request failed: {message}")
        if isinstance(exc, openai.APIError):
            return LLMError.from_code(ErrorCode.UPSTREAM_ERROR, f"LLM error: {message}")
        return LLMError.from_code(ErrorCode.INTERNAL, f"unexpected LLM failure: {message}")

    async def aclose(self) -> None:
        close = getattr(self._client, "close", None)
        if close is not None:
            result = close()
            if hasattr(result, "__await__"):
                await result

    def __repr__(self) -> str:  # pragma: no cover - debugging convenience
        return f"LLMClient(model={self.config.model!r}, base_url={self.config.base_url!r}, session={self._session_id!r})"
