import asyncio
import json

import pytest

from agents import llm
from agents.investigate import load, new_incident_id, run
from agents.report import Evidence, Report, guard
from agents.runbooks import search_runbooks
from tests.test_agents import mock_mode, shop  # noqa: F401  (shared fixtures)


def break_shop(shop, fault):
    if fault:
        shop.inject(fault)
    for _ in range(60):
        shop.pay(100, "INR", "a@example.com")


def investigate():
    incident = new_incident_id()
    return incident, asyncio.run(run(incident))


@pytest.mark.parametrize("fault, cause, action, analysts", [
    (None, "no_incident", "none", 2),
    ("connection_leak", "db_connection_leak", "rollback", 4),
    ("bad_config", "bad_configuration", "rollback", 4),
    ("provider_outage", "provider_outage", "escalate", 4),
])
def test_workflow(shop, fault, cause, action, analysts):
    break_shop(shop, fault)
    incident, state = investigate()
    assert (state["report"]["root_cause"], state["report"]["action"]) == (cause, action)
    assert len(state["findings"]) == analysts and state["round"] == 1
    # Saved to disk, so it can be loaded again later.
    assert asyncio.run(load(incident))["report"] == state["report"]


def test_analysts_run_at_the_same_time(shop):
    break_shop(shop, "bad_config")
    _, state = investigate()
    timeline = [t for t in state["timeline"] if t["source"] != "runbooks"]
    assert max(t["start"] for t in timeline) < min(t["end"] for t in timeline)


def test_low_confidence_gets_exactly_one_more_round(shop, monkeypatch):
    real = llm.mock_reply

    def unsure(role, prompt):
        reply = json.loads(real(role, prompt))
        if role == "reporter":
            reply["confidence"] = 0.1
        return json.dumps(reply)

    monkeypatch.setattr(llm, "mock_reply", unsure)
    break_shop(shop, "bad_config")
    _, state = investigate()
    assert state["round"] == 2
    assert [u["node"] for u in state["usage"]].count("reporter") == 2


def test_runbook_search():
    assert search_runbooks(["PoolTimeout"])["matches"][0]["file"] == "database-connections.md"
    assert search_runbooks([])["matches"] == []


def test_runbooks_and_unread_sources_cannot_justify_a_rollback():
    report = Report(root_cause="bad_configuration", confidence=1, action="rollback",
                    summary="x", evidence=[Evidence(source=s, detail="d")
                                           for s in ("logs", "runbooks", "deployments")])
    checked = guard(report, {"logs", "runbooks"})
    assert checked.action == "escalate"
    assert [e.source for e in checked.evidence] == ["logs", "runbooks"]
