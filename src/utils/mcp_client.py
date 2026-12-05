"""MCP over stdio: tool discovery, OpenAI schema conversion and tool calls."""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError

from ..config import MCPConfig
from ..core.errors import InvalidArgument, RequestTimeout, UpstreamError
from . import json_dumps


@dataclass
class MCPCallResult:
    name: str
    arguments: dict[str, Any]
    request: dict[str, Any]
    response: dict[str, Any]
    payload: Any
    is_error: bool
    duration_ms: int
    text: str


def _text_from_result(result: Any) -> str:
    chunks: list[str] = []
    for item in getattr(result, "content", []) or []:
        item_type = getattr(item, "type", None)
        if item_type == "text":
            chunks.append(getattr(item, "text", ""))
        elif item_type == "resource":
            resource = getattr(item, "resource", None)
            chunks.append(getattr(resource, "text", "") or "")
        elif item_type == "image":
            chunks.append("[image content omitted]")
        elif item_type == "audio":
            chunks.append("[audio content omitted]")
        else:
            chunks.append(json_dumps(item.model_dump(mode="json") if hasattr(item, "model_dump") else str(item)))
    return "\n".join(chunk for chunk in chunks if chunk)


def _parse_payload(result: Any, text: str) -> Any:
    structured = getattr(result, "structured_content", None)
    if structured not in (None, {}, []):
        return structured
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


class MCPClient:
    """A single stdio MCP connection.

    The client never writes session files. It returns an `MCPCallResult`; the
    orchestrator decides how to persist and summarize it.
    """

    def __init__(
        self,
        config: MCPConfig,
        *,
        env_overrides: Mapping[str, str] | None = None,
        cwd: str | None = None,
    ) -> None:
        self.config = config
        self._env_overrides = dict(env_overrides or {})
        self._cwd = cwd or config.cwd
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self._tools: list[Any] | None = None

    @classmethod
    def from_config(
        cls,
        config: MCPConfig,
        *,
        env_overrides: Mapping[str, str] | None = None,
        cwd: str | None = None,
    ) -> "MCPClient":
        return cls(config, env_overrides=env_overrides, cwd=cwd)

    @property
    def session(self) -> ClientSession:
        if self._session is None:
            raise InvalidArgument("MCP client is not started")
        return self._session

    async def start(self) -> None:
        if self._session is not None:
            return
        command = self.config.command or sys.executable
        env = dict(os.environ)
        env.update(self.config.env)
        env.update(self._env_overrides)
        params = StdioServerParameters(
            command=command,
            args=list(self.config.args),
            env=env,
            cwd=self._cwd,
        )
        stack = AsyncExitStack()
        timeout_s = max(0.1, float(self.config.startup_timeout_s))
        try:
            async with asyncio.timeout(timeout_s):
                read_stream, write_stream = await stack.enter_async_context(stdio_client(params))
                session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
                await session.initialize()
        except (asyncio.TimeoutError, TimeoutError) as exc:
            await stack.aclose()
            raise RequestTimeout(
                f"MCP server startup timed out after {timeout_s:g}s"
            ) from exc
        except BaseException:
            await stack.aclose()
            raise
        self._stack = stack
        self._session = session

    async def close(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self._session = None
        self._tools = None

    async def __aenter__(self) -> "MCPClient":
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def list_tools(self, *, refresh: bool = False) -> list[Any]:
        if self._tools is not None and not refresh:
            return list(self._tools)
        result = await self.session.list_tools()
        self._tools = list(result.tools)
        return list(self._tools)

    async def openai_tools(self, allowed: Iterable[str] | None = None, *, refresh: bool = False) -> list[dict[str, Any]]:
        allowed_set = set(allowed) if allowed is not None else None
        tools: list[dict[str, Any]] = []
        for tool in await self.list_tools(refresh=refresh):
            name = tool.name
            if allowed_set is not None and name not in allowed_set:
                continue
            if not isinstance(name, str) or not name:
                raise InvalidArgument("MCP tool has an empty name")
            if not all(char.isalnum() or char in "_-" for char in name):
                raise InvalidArgument(f"MCP tool name is not OpenAI-compatible: {name!r}")
            schema = copy.deepcopy(getattr(tool, "input_schema", None) or {})
            if not isinstance(schema, dict):
                raise InvalidArgument(f"MCP tool {name!r} has a non-object input schema")
            schema.setdefault("type", "object")
            schema.setdefault("properties", {})
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": getattr(tool, "description", "") or "",
                        "parameters": schema,
                    },
                }
            )
        return tools

    async def call_tool(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        timeout_s: float | None = None,
    ) -> MCPCallResult:
        if not name:
            raise InvalidArgument("tool name must not be empty")
        args = dict(arguments or {})
        request = {"name": name, "arguments": args}
        started = time.monotonic()
        try:
            result = await self.session.call_tool(
                name,
                args,
                read_timeout_seconds=timeout_s if timeout_s is not None else self.config.call_timeout_s,
            )
        except MCPError as exc:
            message = str(exc)
            if "timed out" in message.lower() or "timeout" in message.lower():
                raise RequestTimeout(f"MCP tool {name} timed out: {message}") from exc
            raise UpstreamError(f"MCP tool {name} failed: {message}") from exc
        except TimeoutError as exc:
            raise RequestTimeout(f"MCP tool {name} timed out: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 - transport errors are upstream failures
            raise UpstreamError(f"MCP tool {name} failed: {exc}") from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        if not hasattr(result, "content"):
            raise UpstreamError(f"MCP tool {name} returned an unexpected result: {type(result).__name__}")

        text = _text_from_result(result)
        payload = _parse_payload(result, text)
        is_error = bool(getattr(result, "is_error", False))
        if is_error:
            if isinstance(payload, dict) and "ok" in payload:
                normalized = payload
            else:
                normalized = {
                    "ok": False,
                    "error": {
                        "code": "UPSTREAM_ERROR",
                        "message": text or "MCP tool returned an error",
                        "retryable": False,
                        "details": {},
                    },
                }
            payload = normalized

        response = result.model_dump(mode="json") if hasattr(result, "model_dump") else {"content": text}
        return MCPCallResult(
            name=name,
            arguments=args,
            request=request,
            response=response,
            payload=payload,
            is_error=is_error,
            duration_ms=duration_ms,
            text=text,
        )
