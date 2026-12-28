"""A small MCP server for the tests: over stdio, or over HTTP when given a port."""

import os
import sys

from mcp.server import MCPServer

server = MCPServer("demo")


@server.tool()
def add(a: int, b: int) -> str:
    """Add two numbers."""
    return str(a + b)


@server.tool()
def fail() -> str:
    raise ValueError("broken on purpose")


@server.tool()
def seen() -> str:
    return f"{os.environ.get('TOKEN')} {os.environ.get('GEMINI_API_KEY')}"


if __name__ == "__main__":
    print("noise on stderr", file=sys.stderr)
    if len(sys.argv) > 1:
        server.run("streamable-http", port=int(sys.argv[1]))
    else:
        server.run()
