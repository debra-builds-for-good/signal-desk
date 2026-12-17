"""Persistence for alerts, triage runs and reviews.

Converts between the Pydantic models the API and agent use (models.py) and
the relational rows (orm.py). Nothing outside this module and store.py
writes SQL.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.orm import Session, selectinload

from .db import session_scope
from .models import (Alert, AlertGroup, Disposition, Review, ReviewedDecision, Severity,
                     TriageRun)
from .orm import (AlertGroupRow, AlertIndicator, AlertRow, DecisionItem, DecisionRow,
                  GroupMember, ReviewRow, ToolCallRow, TriageRunRow)

ITEM_KINDS = {"rationale": "rationale", "evidence": "evidence",
              "recommended_actions": "action", "guardrail_notes": "guardrail"}


class NotFound(LookupError):
    pass


# ---------------------------------------------------------------- time helpers
def _parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:            # SQLite hands back naive datetimes; they are stored as UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ---------------------------------------------------------------- alerts
def _alert_to_model(r: AlertRow) -> Alert:
    return Alert(
        id=r.id, source=r.source, rule=r.rule, vendor_severity=r.vendor_severity,
        timestamp=_iso(r.occurred_at), host=r.host, user=r.username, description=r.description,
        indicators={i.key: (json.loads(i.value) if i.is_json else i.value) for i in r.indicators},
    )


def upsert_alerts(alerts: list[Alert]) -> int:
    with session_scope() as s:
        for a in alerts:
            row = s.get(AlertRow, a.id) or AlertRow(id=a.id)
            row.source, row.rule, row.vendor_severity = a.source, a.rule, a.vendor_severity
            row.occurred_at, row.host, row.username = _parse_ts(a.timestamp), a.host, a.user
            row.description = a.description
            # Update indicator rows in place by key (delete+insert of the same key would collide).
            existing = {i.key: i for i in row.indicators}
            keep = []
            for n, (k, v) in enumerate(a.indicators.items()):
                ind = existing.get(k) or AlertIndicator(key=k)
                ind.value = v if isinstance(v, str) else json.dumps(v)
                ind.is_json, ind.position = not isinstance(v, str), n
                keep.append(ind)
            row.indicators = keep
            s.add(row)
            s.flush()
    return len(alerts)


def list_alerts(ids: list[str] | None = None, limit: int = 500) -> list[Alert]:
    with session_scope() as s:
        q = select(AlertRow).options(selectinload(AlertRow.indicators)).order_by(AlertRow.occurred_at)
        if ids is not None:
            q = q.where(AlertRow.id.in_(ids))
        rows = s.scalars(q.limit(limit)).all()
        if ids is not None and len(rows) != len(set(ids)):
            missing = sorted(set(ids) - {r.id for r in rows})
            raise NotFound(f"unknown alert ids: {', '.join(missing)}")
        return [_alert_to_model(r) for r in rows]


