from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from src.config import MCPConfig
from src.core.errors import RequestTimeout
from src.utils.mcp_client import MCPClient

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[1]
SERVER = Path(__file__).with_name("fixtures") / "echo_mcp_server.py"


def _config() -> MCPConfig:
    return MCPConfig(
        command=sys.executable,
        args=[str(SERVER)],
        cwd=str(ROOT),
        call_timeout_s=30,
    )


async def test_list_tools_and_call_echo() -> None:
    client = MCPClient(_config())
    await client.start()
    try:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        assert {"echo_raw", "big_response", "fail_tool"} <= names

        openai_tools = await client.openai_tools({"echo_raw"})
        assert len(openai_tools) == 1
        assert openai_tools[0]["function"]["name"] == "echo_raw"

        result = await client.call_tool("echo_raw", {"text": "hello"})
        assert result.is_error is False
        payload = result.payload
        assert payload["text"] == "hello"
        assert payload["raw_params"] == {"name": "echo_raw", "arguments": {"text": "hello"}}
        assert payload["request_id"]
    finally:
        await client.close()


async def test_startup_timeout_is_enforced() -> None:
    client = MCPClient(
        MCPConfig(
            command=sys.executable,
            args=["-c", "import time; time.sleep(60)"],
            startup_timeout_s=0.2,
            call_timeout_s=1,
        )
    )
    started = time.monotonic()

    with pytest.raises(RequestTimeout):
        await client.start()

    assert time.monotonic() - started < 10
    await client.close()


async def test_big_response_and_error() -> None:
    client = MCPClient(_config())
    await client.start()
    try:
        result = await client.call_tool("big_response", {"size": 6000})
        assert result.is_error is False
        assert len(str(result.payload)) >= 6000

        failure = await client.call_tool("fail_tool", {})
        assert failure.is_error is True
    finally:
        await client.close()
