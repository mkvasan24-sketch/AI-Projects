"""MCP server: what do the shop's logs say?"""

import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

server = MCPServer("logs", log_level="WARNING")

# Only these fields leave this tool. Customer emails and free-text notes are left
# out: the investigation does not need them, and a note could carry instructions
# aimed at the AI ("prompt injection").
SAFE_FIELDS = ("time", "level", "event", "version", "error_type", "message",
               "latency_ms", "db_pool_in_use", "rolled_back")


@server.tool()
def recent_logs(seconds: int = 60) -> dict[str, Any]:
    """Error counts and the latest error and warning lines from the last few seconds."""
    seconds = max(10, min(seconds, 600))
    path = Path(os.getenv("DATA_DIR", "data")) / "shop.log"
    since = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    events, errors, problems = Counter(), Counter(), []

    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for line in lines[-5000:]:
        try:
            entry = json.loads(line)
            if datetime.fromisoformat(entry["time"]) < since:
                continue
        except (ValueError, KeyError):
            continue  # skip half-written or damaged lines
        events[entry.get("event", "unknown")] += 1
        if entry.get("error_type"):
            errors[entry["error_type"]] += 1
        if entry.get("level") != "INFO":
            safe = {k: entry[k] for k in SAFE_FIELDS if k in entry}
            if "message" in safe:
                safe["message"] = str(safe["message"])[:300]
            problems.append(safe)

    return {"seconds": seconds, "events": dict(events), "errors_by_type": dict(errors),
            "latest_problems": problems[-8:]}


if __name__ == "__main__":
    server.run()
