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


def run_triage(alerts: list[Alert], use_llm: bool | None = None,
               verbose: bool = False, agent=None) -> TriageRun:
    if use_llm is None:
        use_llm = llm_available() or agent is not None
    groups = group_alerts(alerts)
    trace: list[dict] = []

    if use_llm:
        from .agent import TriageAgent
        agent = agent or TriageAgent(verbose=verbose)
        decisions = [agent.triage(g) for g in groups]
        trace = agent.trace
    else:
        decisions = [triage_offline(g, trace) for g in groups]

    return TriageRun(
        run_id=uuid.uuid4().hex[:12],
        mode="claude" if use_llm else "offline",
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        alerts=alerts,
        groups=groups,
        decisions=[ReviewedDecision(**d.model_dump()) for d in sorted(decisions, key=_queue_order)],
        trace=trace,
    )


def triage_alerts(alerts: list[Alert], use_llm: bool | None = None,
                  verbose: bool = False, agent=None) -> list[TriageDecision]:
    """Decisions only (used by the CLI)."""
    return run_triage(alerts, use_llm, verbose, agent).decisions
