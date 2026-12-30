"""MCP server: how healthy is the shop right now?"""

import os
from typing import Any

import httpx
from mcp.server import MCPServer

server = MCPServer("metrics", log_level="WARNING")


@server.tool()
def current_metrics() -> dict[str, Any]:
    """Error rate, latency, database pool use and error types for recent payments."""
    url = os.getenv("SHOP_URL", "http://127.0.0.1:8000")
    return httpx.get(f"{url}/metrics", timeout=3).raise_for_status().json()


if __name__ == "__main__":
    server.run()
