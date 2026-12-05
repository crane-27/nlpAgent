"""stdio entrypoint for the citeAgent MCP server.

Run with:

    python -m src.mcp_server

The server exposes three logical namespaces (search/evidence/writer) through
one physical MCP process, as specified in docs/initialPlan.md 2.2.
"""

from __future__ import annotations

import logging
import sys

from mcp.server.mcpserver import MCPServer

from .mcp_tools.registry import register_tools
from .mcp_tools.runtime import Runtime


def build_server(runtime: Runtime | None = None) -> MCPServer:
    runtime = runtime or Runtime.from_env()
    server = MCPServer("citeAgent")
    register_tools(server, runtime)
    return server


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    runtime = Runtime.from_env()
    try:
        server = build_server(runtime)
        server.run("stdio")
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
