# AI Incident Response Copilot

Work in progress. Phase 1 of 6 is done: the demo shop, faults, logs, metrics,
rollback, traffic generator and monitor. There is no AI yet.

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
