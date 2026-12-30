"""Collects evidence: three MCP servers, plus the runbook search."""

import asyncio
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from .runbooks import search_runbooks

PROJECT = Path(__file__).resolve().parent.parent

# name -> (server module, tool to call)
TOOLS = {
    "logs": ("mcp_servers.logs_server", "recent_logs"),
    "metrics": ("mcp_servers.metrics_server", "current_metrics"),
    "deployments": ("mcp_servers.deployments_server", "recent_deployments"),
}


class ToolError(Exception):
    pass


async def call_tool(source: str, arguments: dict | None = None) -> dict:
    module, tool = TOOLS[source]
    # The server gets only these two settings. MCP does not pass on the rest of our
    # environment, so tool servers never see the LLM API key or the admin token.
    env = {"DATA_DIR": str(Path(os.getenv("DATA_DIR", "data")).resolve()),
           "SHOP_URL": os.getenv("SHOP_URL", "http://127.0.0.1:8000")}
    parameters = StdioServerParameters(command=sys.executable, args=["-m", module],
                                       env=env, cwd=str(PROJECT))
    try:
        async with Client(parameters, read_timeout_seconds=15) as client:
            result = await client.call_tool(tool, arguments or {})
    except Exception as error:  # a broken tool server must not crash the workflow
        raise ToolError(f"The {source} tool failed: {type(error).__name__}")
    if result.is_error:
        raise ToolError(f"The {source} tool failed. Is the shop running?")
    return result.structured_content


async def _collect() -> dict:
    results = await asyncio.gather(*(call_tool(name) for name in TOOLS))
    evidence = dict(zip(TOOLS, results))
    evidence["runbooks"] = search_runbooks(list(evidence["metrics"]["errors_by_type"]))
    return evidence


def collect_evidence() -> dict:
    """Everything at once, for the single-agent baseline."""
    return asyncio.run(_collect())
