"""A stand-in for a real model, so everything runs without an API key.

These are hand-written rules for our three faults. They prove that the plumbing
works. They say NOTHING about how well an AI would do.
"""

import json
import re

CAUSE_OF_ERROR = {"PoolTimeout": "db_connection_leak",
                  "ProviderConnectionError": "bad_configuration",
                  "ProviderUnavailable": "provider_outage"}
ACTION = {"db_connection_leak": "rollback", "bad_configuration": "rollback",
          "provider_outage": "escalate", "no_incident": "none", "unknown": "escalate"}


def from_errors(errors: dict) -> str:
    if not errors:
        return "unknown"
    return CAUSE_OF_ERROR.get(max(errors, key=errors.get), "unknown")


def finding(source: str, data: dict) -> tuple[str, str]:
    """Returns (what it points to, a short summary) for one source of data."""
    if source == "logs":
        return from_errors(data["errors_by_type"]), f"log errors: {data['errors_by_type']}"
    if source == "metrics":
        cause = ("no_incident" if data["error_rate"] < 0.2
                 else from_errors(data["errors_by_type"]))
        return cause, (f"error rate {data['error_rate']:.0%}, "
                       f"{data['db_pool_leaked']}/{data['db_pool_size']} connections leaked")
    if source == "deployments":
        live = [d for d in data["deployments"] if not d["rolled_back"]]
        if not live:
            return "unknown", "no deployments"
        latest = live[0]
        cause = ("bad_configuration" if "PROVIDER_URL" in latest["config_changes"]
                 else "unknown")
        return cause, (f"latest change: {latest['description']}; settings changed: "
                       f"{list(latest['config_changes'])}")
    files = [m["file"] for m in data["matches"]]
    return "unknown", f"matching runbooks: {files or 'none'}"


def conclude(findings: dict) -> dict:
    """findings: source -> (points_to, summary)."""
    if findings.get("metrics", ("",))[0] == "no_incident":
        cause, confidence = "no_incident", 0.8
    else:
        votes = [c for c, _ in findings.values() if c not in ("unknown", "no_incident")]
        cause = max(votes, key=votes.count) if votes else "unknown"
        confidence = 0.85 if votes.count(cause) >= 2 else 0.4
    evidence = [{"source": s, "detail": text} for s, (c, text) in findings.items()
                if c == cause or (s == "deployments" and ACTION[cause] == "rollback")]
    return {"root_cause": cause, "confidence": confidence, "action": ACTION[cause],
            "summary": f"Mock rules point to {cause}.", "evidence": evidence}


def mock_reply(role: str, prompt: str) -> str:
    data = json.loads(re.search(r"<evidence-\w+>\n(.*)\n</evidence-\w+>", prompt, re.S)[1])
    if role == "supervisor":
        healthy = data["metrics"]["error_rate"] < 0.2
        return json.dumps({"analysts": ["logs", "metrics"] if healthy else
                           ["logs", "metrics", "deployments", "runbooks"]})
    if role == "baseline":
        return json.dumps(conclude({s: finding(s, d) for s, d in data.items()}))
    if role == "reporter":
        return json.dumps(conclude({f["source"]: (f["points_to"], f["summary"])
                                    for f in data["findings"]}))
    points_to, summary = finding(role, data)  # one of the four analysts
    return json.dumps({"points_to": points_to, "summary": summary})
