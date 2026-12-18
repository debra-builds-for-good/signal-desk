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


