"""Run the multi-agent investigation.

python -m agents.investigate               investigate the shop now
python -m agents.investigate --show ID     show a saved investigation again
"""

import asyncio
import os
import secrets
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from .baseline import print_report
from .evidence import ToolError
from .graph import build_graph
from .report import Report

TIME_LIMIT_SECONDS = 180


def checkpoint_file() -> str:
    folder = Path(os.getenv("DATA_DIR", "data"))
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / "checkpoints.db")


def new_incident_id() -> str:
    return f"inc-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"


async def run(incident_id: str) -> dict:
    """Every step is saved under incident_id as it finishes."""
    async with AsyncSqliteSaver.from_conn_string(checkpoint_file()) as saver:
        config = {"configurable": {"thread_id": incident_id}, "recursion_limit": 20}
        return await asyncio.wait_for(build_graph(saver).ainvoke({}, config),
                                      TIME_LIMIT_SECONDS)


async def load(incident_id: str) -> dict:
    async with AsyncSqliteSaver.from_conn_string(checkpoint_file()) as saver:
        config = {"configurable": {"thread_id": incident_id}}
        return (await build_graph(saver).aget_state(config)).values


def print_result(incident_id: str, state: dict) -> None:
    if os.getenv("LLM_MODE", "mock") == "mock":
        print("*** MOCK MODE: hand-written rules, not an AI ***")
    print(f"Incident {incident_id}  |  {state['severity']}  |  rounds: {state['round']}")
    timeline = state.get("timeline", [])
    if timeline:
        zero = min(t["start"] for t in timeline)
        for t in sorted(timeline, key=lambda t: (t["round"], t["start"])):
            print(f"  round {t['round']} {t['source']:<12} "
                  f"started +{t['start'] - zero:.2f}s  finished +{t['end'] - zero:.2f}s")
    print_report(Report.model_validate(state["report"]))
    usage = state.get("usage", [])
    print(f"Model calls {sum(u['calls'] for u in usage)}, "
          f"tokens {sum(u['tokens'] for u in usage)}")


def main(args: list[str]) -> None:
    load_dotenv()
    if args[:1] == ["--show"] and len(args) == 2:
        state = asyncio.run(load(args[1]))
        if "report" not in state:
            raise SystemExit("No finished investigation with that ID.")
        print_result(args[1], state)
        return
    if args:
        raise SystemExit(__doc__)
    incident_id, started = new_incident_id(), time.perf_counter()
    try:
        state = asyncio.run(run(incident_id))
    except ToolError as error:
        raise SystemExit(str(error))
    except TimeoutError:
        raise SystemExit("The investigation took too long and was stopped.")
    print_result(incident_id, state)
    print(f"Took {time.perf_counter() - started:.1f}s. "
          f"Show again: python -m agents.investigate --show {incident_id}")


if __name__ == "__main__":
    main(sys.argv[1:])
