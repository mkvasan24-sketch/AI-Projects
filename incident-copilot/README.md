# AI Incident Response Copilot

Work in progress. Phases 1 to 3 of 6 are done: the demo shop, faults, logs, metrics,
rollback, traffic generator, monitor, MCP tools, a single-agent baseline and a multi-agent workflow.

## Setup (Windows PowerShell, Python 3.11+)

    py -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    .\.venv\Scripts\python -m scripts.setup_env
    .\.venv\Scripts\python -m pytest

On macOS or Linux use `python3` and `.venv/bin/python`.

## Try it

Open three PowerShell windows in this folder and run `.\.venv\Scripts\Activate.ps1`
in each. (If PowerShell blocks the script, keep using `.\.venv\Scripts\python` instead.)

    python -m shop.app          # window 1
    python -m monitor.traffic   # window 2
    python -m monitor.monitor   # window 3

In a fourth window:

    python -m scripts.demo fault connection_leak   # wait about 10 seconds
    python -m scripts.demo status
    python -m scripts.demo rollback                # wait about 30 seconds
    python -m scripts.demo status

Other faults: `bad_config`, `provider_outage`, `harmless_deploy`.
`python -m scripts.demo reset` returns to a clean start.

## Investigate with the single-agent baseline

With the shop and traffic running, break something, wait about 15 seconds, then run:

    python -m scripts.demo fault bad_config
    python -m agents.baseline

It runs in mock mode (hand-written rules, not an AI) unless `.env` sets `LLM_MODE=real`
and the `LLM_*` values shown in `.env.example`.

## Investigate with the multi-agent workflow

    python -m agents.investigate
    python -m agents.investigate --show <incident-id>

    triage -> supervisor -> log, metrics, change, runbook analysts (parallel) -> reporter
                   ^                                                              |
                   +----------------- one extra round if unsure ------------------+
