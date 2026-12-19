"""Lightweight connection handling for MCP servers (evaluation harness).

Targets the `mcp` 2.x Python SDK (pinned in requirements.txt). Two things here are
on the 2026-07-28 deprecation path and will need updating when the harness moves
to that spec:
  - SSE transport (MCPConnectionSSE) is superseded by Streamable HTTP.
  - ClientSession.initialize() performs the pre-2026 initialize/initialized
    handshake, which the stateless 2026-07-28 protocol removes; discovery moves to
    server/discover (ClientSession.discover(), or the high-level Client's
    mode='auto'). A lowlevel ClientSession you initialize() yourself still talks to
    every server that answers initialize, which today is all of them.
Neither blocks today; both are flagged so the migration is deliberate, not a
silent breakage.

v1 -> v2 changes applied here (see the SDK's docs/migration.md):
  - streamablehttp_client was removed; streamable_http_client takes a pre-built
    httpx2.AsyncClient for headers and timeouts, and yields (read, write).
  - Protocol model fields are snake_case: Tool.inputSchema is Tool.input_schema.
"""

# Adapted (modified) from the "mcp-builder" skill in anthropics/skills
# (https://github.com/anthropics/skills), licensed under Apache-2.0.
# See LICENSE.txt in this directory.

from abc import ABC, abstractmethod
from contextlib import AsyncExitStack
from typing import Any

from contextlib import asynccontextmanager

import httpx2
from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

# v1's streamablehttp_client defaulted to 30 s for requests and 5 min for the
# long-lived SSE read; a bare httpx2.AsyncClient would fall back to a flat 5 s.
HTTP_TIMEOUT = httpx2.Timeout(30.0, read=300.0)


class MCPConnection(ABC):
    """Base class for MCP server connections."""

    def __init__(self):
        self.session = None
        self._stack = None

    @abstractmethod
    def _create_context(self):
        """Create the connection context based on connection type."""

    async def __aenter__(self):
        """Initialize MCP server connection."""
        self._stack = AsyncExitStack()
        await self._stack.__aenter__()

        try:
            ctx = self._create_context()
            result = await self._stack.enter_async_context(ctx)

            if len(result) == 2:
                read, write = result
            elif len(result) == 3:
                read, write, _ = result
            else:
                raise ValueError(f"Unexpected context result: {result}")

            session_ctx = ClientSession(read, write)
            self.session = await self._stack.enter_async_context(session_ctx)
            await self.session.initialize()
            return self
        except BaseException:
            await self._stack.__aexit__(None, None, None)
            raise

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Clean up MCP server connection resources."""
        if self._stack:
            await self._stack.__aexit__(exc_type, exc_val, exc_tb)
        self.session = None
        self._stack = None

    async def list_tools(self) -> list[dict[str, Any]]:
        """Retrieve available tools from the MCP server."""
        response = await self.session.list_tools()
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
            }
            for tool in response.tools
        ]

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        """Call a tool on the MCP server with provided arguments."""
        result = await self.session.call_tool(tool_name, arguments=arguments)
        return result.content


class MCPConnectionStdio(MCPConnection):
    """MCP connection using standard input/output."""

    def __init__(self, command: str, args: list[str] = None, env: dict[str, str] = None):
        super().__init__()
        self.command = command
        self.args = args or []
        self.env = env

    def _create_context(self):
        return stdio_client(
            StdioServerParameters(command=self.command, args=self.args, env=self.env)
        )


class MCPConnectionSSE(MCPConnection):
    """MCP connection using Server-Sent Events."""

    def __init__(self, url: str, headers: dict[str, str] = None):
        super().__init__()
        self.url = url
        self.headers = headers or {}

    def _create_context(self):
        return sse_client(url=self.url, headers=self.headers)


class MCPConnectionHTTP(MCPConnection):
    """MCP connection using Streamable HTTP."""

    def __init__(self, url: str, headers: dict[str, str] = None):
        super().__init__()
        self.url = url
        self.headers = headers or {}

    def _create_context(self):
        return _streamable_http(self.url, self.headers)


@asynccontextmanager
async def _streamable_http(url: str, headers: dict[str, str]):
    """Streamable HTTP over a client this harness owns, closed with the connection."""
    async with httpx2.AsyncClient(headers=headers, timeout=HTTP_TIMEOUT) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            yield streams


def create_connection(
    transport: str,
    command: str = None,
    args: list[str] = None,
    env: dict[str, str] = None,
    url: str = None,
    headers: dict[str, str] = None,
) -> MCPConnection:
    """Factory function to create the appropriate MCP connection.

    Args:
        transport: Connection type ("stdio", "sse", or "http")
        command: Command to run (stdio only)
        args: Command arguments (stdio only)
        env: Environment variables (stdio only)
        url: Server URL (sse and http only)
        headers: HTTP headers (sse and http only)

    Returns:
        MCPConnection instance
    """
    transport = transport.lower()

    if transport == "stdio":
        if not command:
            raise ValueError("Command is required for stdio transport")
        return MCPConnectionStdio(command=command, args=args, env=env)

    elif transport == "sse":
        if not url:
            raise ValueError("URL is required for sse transport")
        return MCPConnectionSSE(url=url, headers=headers)

    elif transport in ["http", "streamable_http", "streamable-http"]:
        if not url:
            raise ValueError("URL is required for http transport")
        return MCPConnectionHTTP(url=url, headers=headers)

    else:
        raise ValueError(f"Unsupported transport type: {transport}. Use 'stdio', 'sse', or 'http'")
