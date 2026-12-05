"""Small stdio MCP server used by the client and trajectory tests."""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer

server = MCPServer("echo")


def _raw_params(ctx: Context) -> dict:
    params = ctx.request_context.params
    try:
        return dict(params or {})
    except (TypeError, ValueError):
        if hasattr(params, "model_dump"):
            return params.model_dump(mode="json")
        if hasattr(params, "__dict__"):
            return dict(params.__dict__)
        return {"repr": repr(params)}


@server.tool()
async def echo_raw(text: str, ctx: Context) -> dict:
    return {
        "text": text,
        "raw_params": _raw_params(ctx),
        "request_id": ctx.request_id,
    }


@server.tool()
async def big_response(size: int) -> str:
    return "x" * max(0, size)


@server.tool()
async def fail_tool() -> dict:
    raise RuntimeError("intentional tool failure")


if __name__ == "__main__":
    server.run("stdio")
