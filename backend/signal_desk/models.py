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


