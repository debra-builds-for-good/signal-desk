"""Policy checks applied to every decision, whoever produced it.

The model proposes; these rules decide whether a human must look. They are
plain code so the security team can read and change them without prompt work.
"""
from __future__ import annotations

from . import store
from .models import AlertGroup, Disposition, Severity, TriageDecision

SEV_ORDER = [Severity.info, Severity.low, Severity.medium, Severity.high, Severity.critical]
AUTO_CLOSE_MIN_CONFIDENCE = 0.85
CLOSING = {Disposition.false_positive, Disposition.benign_true_positive}


def _rank(s: Severity) -> int:
    return SEV_ORDER.index(s)


def apply_guardrails(group: AlertGroup, d: TriageDecision) -> TriageDecision:
    notes: list[str] = []
    review = False

    max_vendor = max((a.vendor_severity for a in group.alerts), key=_rank)
    critical_asset = any(
        (store.get_asset(a.host) or {}).get("criticality") == "critical"
        for a in group.alerts if a.host
    )

    # 1. Never auto-close anything the vendor rated critical or that touches a crown-jewel asset.
    if d.disposition in CLOSING and (max_vendor == Severity.critical or critical_asset):
        notes.append("Closing disposition on critical alert/asset: forced to investigate.")
        d.disposition = Disposition.investigate
        review = True

    # 2. Don't let the agent downgrade more than one level below the vendor without review.
    if _rank(max_vendor) - _rank(d.severity) >= 2:
        notes.append(f"Severity lowered from vendor '{max_vendor.value}' to '{d.severity.value}': needs review.")
        review = True

    # 3. Low-confidence closures need a human.
    if d.disposition in CLOSING and d.confidence < AUTO_CLOSE_MIN_CONFIDENCE:
        notes.append(f"Confidence {d.confidence:.2f} below auto-close threshold {AUTO_CLOSE_MIN_CONFIDENCE}.")
        review = True

    # 4. Escalations and open investigations always go to a person.
    if d.disposition in {Disposition.escalate, Disposition.investigate}:
        review = True

    # 5. A decision with no evidence is not trusted.
    if not d.evidence:
        notes.append("No evidence cited.")
        review = True

    d.needs_human_review = review
    d.guardrail_notes = notes
    return d
