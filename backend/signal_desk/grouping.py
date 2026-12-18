"""Deterministic dedupe + grouping, run before the LLM.

Doing this in code (not in the model) keeps it cheap, repeatable and auditable:
- Exact duplicates (same rule + host + user + indicators) are folded into one.
- Remaining alerts are clustered when they share an entity (host, user, or
  an indicator value) within a time window.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from .models import Alert, AlertGroup

WINDOW = timedelta(minutes=30)
# Indicator keys worth linking on (avoid generic values like process names).
LINK_KEYS = {"domain", "ip", "hash", "sender"}


def _ts(a: Alert) -> datetime:
    return datetime.fromisoformat(a.timestamp.replace("Z", "+00:00"))


def _fingerprint(a: Alert) -> str:
    return json.dumps([a.rule, a.host, a.user, a.indicators], sort_keys=True)


def _entities(a: Alert) -> set[str]:
    ents = set()
    if a.host:
        ents.add(f"host:{a.host}")
    if a.user and a.user not in {"SYSTEM"}:
        ents.add(f"user:{a.user}")
    for k, v in a.indicators.items():
        if k in LINK_KEYS and isinstance(v, str):
            ents.add(f"{k}:{v}")
    return ents


