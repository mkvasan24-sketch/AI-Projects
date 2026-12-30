"""The shapes of the answers that agents must give."""

from typing import Literal

from pydantic import BaseModel, Field

Source = Literal["logs", "metrics", "deployments", "runbooks"]
RootCause = Literal["db_connection_leak", "bad_configuration", "provider_outage",
                    "no_incident", "unknown"]


class Evidence(BaseModel):
    source: Source
    detail: str = Field(max_length=400)


class Report(BaseModel):
    root_cause: RootCause
    confidence: float = Field(ge=0, le=1)
    action: Literal["rollback", "escalate", "none"]
    summary: str = Field(max_length=600)
    evidence: list[Evidence] = Field(max_length=8)


class Finding(BaseModel):
    """What one analyst concluded from its own data."""

    points_to: RootCause
    summary: str = Field(max_length=600)


class Plan(BaseModel):
    """Which analysts the supervisor wants to run."""

    analysts: list[Source]


def safe_report(reason: str) -> Report:
    """Used when the model cannot give a valid answer: hand over to a human."""
    return Report(root_cause="unknown", confidence=0, action="escalate",
                  summary=reason, evidence=[])


def guard(report: Report, collected: set[str]) -> Report:
    """Rules in code, applied whatever the model says."""
    # Drop evidence that cites a source nobody looked at.
    evidence = [e for e in report.evidence if e.source in collected]
    report = report.model_copy(update={"evidence": evidence})
    # A rollback needs two sources about the incident. A runbook is only advice.
    if report.action == "rollback" and len({e.source for e in evidence} - {"runbooks"}) < 2:
        return report.model_copy(update={
            "action": "escalate",
            "summary": ("Rollback withheld, evidence from only one source. "
                        + report.summary)[:600]})
    return report
