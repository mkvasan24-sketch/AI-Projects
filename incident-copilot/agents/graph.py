"""The multi-agent workflow.

triage -> supervisor -> analysts (in parallel) -> reporter
                ^                                    |
                +------ only if confidence is low ---+   (at most one extra round)
"""

import asyncio
import operator
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from .evidence import ToolError, call_tool
from .llm import ask
from .prompts import ANALYSTS, REPORTER, SUPERVISOR, data_block
from .report import Finding, Plan, Report, guard, safe_report
from .runbooks import search_runbooks

SOURCES = ["logs", "metrics", "deployments", "runbooks"]
MAX_ROUNDS = 2
LOW_CONFIDENCE = 0.6


class State(TypedDict, total=False):
    """Shared notebook. Only plain dicts and lists, so it saves cleanly."""

    metrics: dict
    severity: str
    round: int
    chosen: list[str]
    # Several analysts write at the same time, so these lists are ADDED together.
    findings: Annotated[list[dict], operator.add]
    usage: Annotated[list[dict], operator.add]
    timeline: Annotated[list[dict], operator.add]
    report: dict


async def triage(state: State) -> dict:
    """Severity is a simple rule, so no model is needed (cheaper and predictable)."""
    metrics = await call_tool("metrics")
    rate = metrics["error_rate"]
    severity = "SEV1" if rate >= 0.5 else "SEV2" if rate >= 0.2 else "SEV3"
    return {"metrics": metrics, "severity": severity, "round": 0}


async def supervisor(state: State) -> dict:
    round_number = state["round"] + 1
    data = {"metrics": state["metrics"], "severity": state["severity"],
            "round": round_number, "previous_report": state.get("report")}
    result = await asyncio.to_thread(
        ask, "supervisor", SUPERVISOR, data_block("Plan the investigation.", data),
        Plan, Plan(analysts=SOURCES))
    chosen = [s for s in SOURCES if s in result.value.analysts] or SOURCES
    return {"chosen": chosen, "round": round_number,
            "usage": [result.usage("supervisor")]}


def make_analyst(source: str):
    async def analyst(state: State) -> dict:
        started = time.time()
        try:
            if source == "runbooks":
                data = search_runbooks(list(state["metrics"]["errors_by_type"]))
            elif source == "logs":  # a second round looks further back
                data = await call_tool("logs", {"seconds": 60 if state["round"] == 1 else 300})
            else:
                data = await call_tool(source)
        except ToolError as error:
            return {"findings": [{"source": source, "points_to": "unknown",
                                  "summary": str(error), "failed": True,
                                  "round": state["round"]}]}
        result = await asyncio.to_thread(
            ask, source, ANALYSTS[source], data_block("Analyse your data.", data),
            Finding, Finding(points_to="unknown", summary="No valid analysis."))
        return {"findings": [{"source": source, "round": state["round"],
                              **result.value.model_dump()}],
                "usage": [result.usage(source)],
                "timeline": [{"source": source, "round": state["round"],
                              "start": started, "end": time.time()}]}
    return analyst


async def reporter(state: State) -> dict:
    # Keep each analyst's newest finding, and leave out tools that failed.
    latest = {f["source"]: f for f in state["findings"] if not f.get("failed")}
    data = {"severity": state["severity"], "findings": list(latest.values())}
    result = await asyncio.to_thread(
        ask, "reporter", REPORTER, data_block("Write the report.", data),
        Report, safe_report("No model gave a valid answer."))
    report = guard(result.value, set(latest))
    return {"report": report.model_dump(), "usage": [result.usage("reporter")]}


def pick_analysts(state: State) -> list[str]:
    return [f"{source}_analyst" for source in state["chosen"]]  # these run in parallel


def another_round(state: State) -> str:
    unsure = state["report"]["confidence"] < LOW_CONFIDENCE
    return "supervisor" if unsure and state["round"] < MAX_ROUNDS else END


def build_graph(checkpointer):
    graph = StateGraph(State)
    graph.add_node("triage", triage)
    graph.add_node("supervisor", supervisor)
    graph.add_node("reporter", reporter)
    names = [f"{source}_analyst" for source in SOURCES]
    for source, name in zip(SOURCES, names):
        graph.add_node(name, make_analyst(source))
        graph.add_edge(name, "reporter")
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "supervisor")
    graph.add_conditional_edges("supervisor", pick_analysts, names)
    graph.add_conditional_edges("reporter", another_round, ["supervisor", END])
    return graph.compile(checkpointer=checkpointer)
