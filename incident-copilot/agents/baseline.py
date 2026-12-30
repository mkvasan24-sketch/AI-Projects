"""Single-agent baseline: one prompt with all the evidence, one model call.

Run while the shop is broken:  python -m agents.baseline
It only reports. It cannot change anything.
"""

import time

from dotenv import load_dotenv

from .evidence import ToolError, collect_evidence
from .llm import Result, ask
from .prompts import BASELINE, data_block
from .report import Report, guard, safe_report


def investigate(evidence: dict) -> Result:
    result = ask("baseline", BASELINE, data_block("Investigate this alert.", evidence),
                 Report, safe_report("No model gave a valid answer."))
    result.value = guard(result.value, set(evidence))
    return result


def print_report(report: Report) -> None:
    print(f"Root cause : {report.root_cause}")
    print(f"Confidence : {report.confidence:.0%}")
    print(f"Action     : {report.action} (suggestion only)")
    print(f"Summary    : {report.summary}")
    for item in report.evidence:
        print(f"  [{item.source}] {item.detail}")


def main() -> None:
    load_dotenv()
    started = time.perf_counter()
    try:
        evidence = collect_evidence()
    except ToolError as error:
        raise SystemExit(str(error))
    result = investigate(evidence)
    if result.model == "mock-rules":
        print("*** MOCK MODE: hand-written rules, not an AI ***")
    print_report(result.value)
    print(f"Model {result.model}, {result.calls} model calls, "
          f"{result.prompt_tokens + result.completion_tokens} tokens, "
          f"{time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
