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


def group_alerts(alerts: list[Alert]) -> list[AlertGroup]:
    alerts = sorted(alerts, key=_ts)

    # 1. Dedupe exact repeats within the window.
    primaries: list[Alert] = []
    dupes: dict[str, list[str]] = {}
    seen: dict[str, Alert] = {}
    for a in alerts:
        fp = _fingerprint(a)
        first = seen.get(fp)
        if first and _ts(a) - _ts(first) <= WINDOW:
            dupes.setdefault(first.id, []).append(a.id)
            continue
        seen[fp] = a
        primaries.append(a)

    # 2. Union-find over shared entities within the window.
    parent = {a.id: a.id for a in primaries}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    links: dict[str, set[str]] = {}
    for i, a in enumerate(primaries):
        for b in primaries[i + 1:]:
            shared = _entities(a) & _entities(b)
            if shared and abs(_ts(b) - _ts(a)) <= WINDOW:
                parent[find(b.id)] = find(a.id)
                links.setdefault(find(a.id), set()).update(shared)

    clusters: dict[str, list[Alert]] = {}
    for a in primaries:
        clusters.setdefault(find(a.id), []).append(a)

    groups = []
    for n, (root, members) in enumerate(clusters.items(), start=1):
        dup_ids = [d for m in members for d in dupes.get(m.id, [])]
        shared = sorted(links.get(root, set()))
        if len(members) > 1:
            reason = f"Linked by shared entities: {', '.join(shared)}"
        else:
            reason = "Single alert"
        if dup_ids:
            reason += f"; folded {len(dup_ids)} duplicate(s)"
        groups.append(AlertGroup(
            group_id=f"GRP-{n:03d}",
            alert_ids=[m.id for m in members],
            duplicate_ids=dup_ids,
            reason=reason,
            alerts=members,
        ))
    return groups
