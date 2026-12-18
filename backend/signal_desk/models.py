"""Data models for Signal Desk triage."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Disposition(str, Enum):
    escalate = "escalate"                       # open an incident / page on-call
    investigate = "investigate"                 # analyst needs to dig in
    benign_true_positive = "benign_true_positive"  # real activity, expected/authorised
    false_positive = "false_positive"           # detection misfired


class Alert(BaseModel):
    id: str
    source: str
    rule: str
    vendor_severity: Severity
    timestamp: str
    host: Optional[str] = None
    user: Optional[str] = None
    indicators: dict[str, Any] = Field(default_factory=dict)
    description: str = ""


class AlertGroup(BaseModel):
    """A cluster of alerts the agent triages together."""
    group_id: str
    alert_ids: list[str]
    duplicate_ids: list[str] = Field(default_factory=list)  # exact repeats folded in
    reason: str
    alerts: list[Alert]


class TriageDecision(BaseModel):
    group_id: str
    alert_ids: list[str]
    severity: Severity
    disposition: Disposition
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str
    rationale: list[str]
    evidence: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    needs_human_review: bool = True
    guardrail_notes: list[str] = Field(default_factory=list)
    triaged_by: str = "agent"


class Review(BaseModel):
    """An analyst's accept/override of an agent decision (the feedback loop)."""
    action: str                                  # "accept" | "override"
    analyst: str = "analyst"
    disposition: Optional[Disposition] = None    # final values after review
    severity: Optional[Severity] = None
    note: str = ""
    reviewed_at: str = ""


class ReviewedDecision(TriageDecision):
    review: Optional[Review] = None


class TriageRun(BaseModel):
    """Everything the UI needs from one triage run."""
    run_id: str
    mode: str                                    # "claude" | "offline"
    started_at: str
    alerts: list[Alert]
    groups: list[AlertGroup]
    decisions: list[ReviewedDecision]
    trace: list[dict[str, Any]] = Field(default_factory=list)
