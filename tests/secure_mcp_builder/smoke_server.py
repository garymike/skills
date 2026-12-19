"""Minimal MCP server for the harness smoke test. Not shipped with any skill.

    python smoke_server.py stdio
    python smoke_server.py http <port>    # streamable HTTP on 127.0.0.1:<port>/mcp
"""

import sys

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("harness-smoke")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


if __name__ == "__main__":
    if sys.argv[1:2] == ["http"]:
        mcp.run(transport="streamable-http", host="127.0.0.1", port=int(sys.argv[2]))
    else:
        mcp.run(transport="stdio")
