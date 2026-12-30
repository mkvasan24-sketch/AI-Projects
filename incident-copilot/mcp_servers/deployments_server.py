"""MCP server: what changed recently?"""

import os
from datetime import datetime, timezone
from typing import Any

import httpx
from mcp.server import MCPServer

server = MCPServer("deployments", log_level="WARNING")


def describe(history: list[dict], limit: int = 5) -> list[dict]:
    """Add each version's age and the settings it changed. `history` is newest first."""
    now = datetime.now(timezone.utc)
    result = []
    for index, item in enumerate(history[:limit]):
        previous = next((d for d in history[index + 1:] if not d["rolled_back_at"]), None)
        changes = {}
        if previous:
            changes = {key: {"old": previous["config"].get(key), "new": value}
                       for key, value in item["config"].items()
                       if previous["config"].get(key) != value}
        age = now - datetime.fromisoformat(item["deployed_at"])
        result.append({"version": item["version"], "description": item["description"],
                       "seconds_ago": int(age.total_seconds()),
                       "rolled_back": bool(item["rolled_back_at"]),
                       "config_changes": changes})
    return result


@server.tool()
def recent_deployments() -> dict[str, Any]:
    """The latest deployments, newest first, with the settings each one changed."""
    url = os.getenv("SHOP_URL", "http://127.0.0.1:8000")
    history = httpx.get(f"{url}/deployments", timeout=3).raise_for_status().json()
    return {"deployments": describe(history)}


if __name__ == "__main__":
    server.run()
