"""End-to-end smoke test for secure-mcp-builder's evaluation harness.

Connects the harness's own connections.py to a real MCP server over stdio and
over streamable HTTP, lists tools and calls one, using exactly the versions
pinned in skills/secure-mcp-builder/scripts/requirements.txt.

Why it exists: Dependabot's mcp 1.30 -> 2.3 bump (#43) went green on every check
while the harness failed at import, because nothing in CI ever imported it.

    python -m pip install -r skills/secure-mcp-builder/scripts/requirements.txt
    python tests/secure_mcp_builder/smoke_connections.py
"""

import asyncio
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "skills" / "secure-mcp-builder" / "scripts"
SERVER = HERE / "smoke_server.py"
sys.path.insert(0, str(SCRIPTS))

import connections  # noqa: E402  (the module under test)
import evaluation  # noqa: E402,F401  (import alone proves its dependencies resolve)


async def exercise(conn, label: str) -> None:
    async with conn:
        tools = await conn.list_tools()
        names = [t["name"] for t in tools]
        assert names == ["add"], f"{label}: tools {names}"
        schema = tools[0]["input_schema"]
        assert set(schema.get("properties", {})) == {"a", "b"}, f"{label}: schema {schema}"
        content = await conn.call_tool("add", {"a": 2, "b": 3})
        text = "".join(getattr(c, "text", "") for c in content)
        assert text.strip() == "5", f"{label}: call_tool returned {content!r}"
    print(f"ok  {label}: list_tools -> {names}, call_tool add(2, 3) -> {text.strip()}")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_port(port: int, proc: subprocess.Popen, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"HTTP server exited early with {proc.returncode}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"HTTP server did not listen on {port} within {timeout}s")


async def main() -> None:
    await exercise(
        connections.create_connection("stdio", command=sys.executable, args=[str(SERVER), "stdio"]),
        "stdio",
    )

    port = free_port()
    proc = subprocess.Popen([sys.executable, str(SERVER), "http", str(port)])
    try:
        wait_for_port(port, proc)
        await exercise(
            connections.create_connection(
                "http", url=f"http://127.0.0.1:{port}/mcp", headers={"X-Harness-Smoke": "1"}
            ),
            "streamable HTTP",
        )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    asyncio.run(main())
