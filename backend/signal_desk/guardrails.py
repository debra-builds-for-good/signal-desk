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


