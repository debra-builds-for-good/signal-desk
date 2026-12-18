"""End-to-end triage: alerts -> groups -> decisions, sorted for the analyst queue."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from .grouping import group_alerts
from .models import Alert, ReviewedDecision, Severity, TriageDecision, TriageRun
from .offline import triage_offline

_SEV_RANK = {s: i for i, s in enumerate(Severity)}


def llm_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _queue_order(d: TriageDecision):
    # Needs-review first, then by severity, then confidence.
    return (not d.needs_human_review, -_SEV_RANK[d.severity], -d.confidence)


