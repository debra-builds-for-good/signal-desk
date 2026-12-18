"""Read-only lookups the agent's tools use, backed by the reference tables.

In production, keep these tables in sync from your CMDB, IdP, threat-intel
platform and SOAR (or swap a function for a live API call). Return shapes
must stay the same: the agent and offline triage depend on them.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from .db import session_scope
from .models import Alert
from .orm import Asset, DirectoryUser, DispositionHistory, ThreatIntel


def load_alerts(path: str | Path | None = None) -> list[Alert]:
    """Alerts from a JSON file if given, otherwise from the database."""
    if path:
        import json
        return [Alert(**a) for a in json.loads(Path(path).read_text())]
    from .repository import list_alerts
    return list_alerts()


def _drop_none(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


def get_asset(host: str) -> dict | None:
    with session_scope() as s:
        a = s.get(Asset, host)
        if a is None:
            return None
        return _drop_none({"owner": a.owner, "department": a.department,
                           "criticality": a.criticality.value, "os": a.os, "notes": a.notes})


def get_user(user: str) -> dict | None:
    with session_scope() as s:
        u = s.get(DirectoryUser, user)
        if u is None:
            return None
        return _drop_none({"title": u.title, "privileged": u.privileged,
                           "location": u.location, "notes": u.notes})


def get_reputation(indicator: str) -> dict:
    with session_scope() as s:
        t = s.scalar(select(ThreatIntel).where(ThreatIntel.indicator == indicator)
                     .options(selectinload(ThreatIntel.tags)))
        if t is None:
            return {"verdict": "unknown", "score": None, "tags": []}
        out = {"verdict": t.verdict, "score": t.score, "tags": [x.tag for x in t.tags]}
        if t.first_seen:
            out["first_seen"] = t.first_seen.isoformat()
        return out


def get_history(rule: str, host: str | None = None, user: str | None = None,
                domain: str | None = None) -> list[dict]:
    """Past dispositions for a rule. A NULL host/user/domain on a row means it applies to any."""
    q = select(DispositionHistory).where(DispositionHistory.rule == rule)
    if host:
        q = q.where(or_(DispositionHistory.host.is_(None), DispositionHistory.host == host))
    if user:
        q = q.where(or_(DispositionHistory.username.is_(None), DispositionHistory.username == user))
    if domain:
        q = q.where(or_(DispositionHistory.domain.is_(None), DispositionHistory.domain == domain))
    with session_scope() as s:
        return [_drop_none({"rule": h.rule, "host": h.host, "user": h.username, "domain": h.domain,
                            "disposition": h.disposition.value, "count": h.case_count, "note": h.note})
                for h in s.scalars(q.order_by(DispositionHistory.id))]
