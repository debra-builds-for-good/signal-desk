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


# ---------------------------------------------------------------- runs
def save_run(run: TriageRun, model: str | None = None) -> None:
    groups = {g.group_id: g for g in run.groups}
    with session_scope() as s:
        row = TriageRunRow(id=run.run_id, mode=run.mode, model=model, started_at=_parse_ts(run.started_at),
                           finished_at=datetime.now(timezone.utc), alert_count=len(run.alerts))
        for pos, d in enumerate(run.decisions):
            g = groups[d.group_id]
            grow = AlertGroupRow(group_key=g.group_id, reason=g.reason)
            members = [(aid, False) for aid in g.alert_ids] + [(aid, True) for aid in g.duplicate_ids]
            grow.members = [GroupMember(alert_id=aid, is_duplicate=dup, position=n)
                            for n, (aid, dup) in enumerate(members)]
            drow = DecisionRow(severity=d.severity, disposition=d.disposition, confidence=d.confidence,
                               summary=d.summary, needs_human_review=d.needs_human_review,
                               triaged_by=d.triaged_by, queue_position=pos)
            drow.items = [DecisionItem(kind=kind, position=n, text=text)
                          for field, kind in ITEM_KINDS.items()
                          for n, text in enumerate(getattr(d, field))]
            grow.decision = drow
            row.groups.append(grow)
        row.tool_calls = [ToolCallRow(group_key=t["group"], step=t.get("step", n), tool=t["tool"],
                                      input=t.get("input") or {}, result=t.get("result"))
                          for n, t in enumerate(run.trace)]
        s.add(row)


def _load_run(s: Session, run_id: str) -> TriageRunRow:
    row = s.scalar(
        select(TriageRunRow).where(TriageRunRow.id == run_id).options(
            selectinload(TriageRunRow.groups).selectinload(AlertGroupRow.members)
            .selectinload(GroupMember.alert).selectinload(AlertRow.indicators),
            selectinload(TriageRunRow.groups).selectinload(AlertGroupRow.decision)
            .selectinload(DecisionRow.items),
            selectinload(TriageRunRow.groups).selectinload(AlertGroupRow.decision)
            .selectinload(DecisionRow.reviews),
            selectinload(TriageRunRow.tool_calls),
        ))
    if row is None:
        raise NotFound("run not found")
    return row


def _review_model(r: ReviewRow | None) -> Review | None:
    if r is None:
        return None
    return Review(action=r.action, analyst=r.analyst, disposition=r.disposition, severity=r.severity,
                  note=r.note, reviewed_at=_iso(r.reviewed_at))


def _decision_model(g: AlertGroupRow) -> ReviewedDecision:
    d = g.decision
    items: dict[str, list[str]] = {f: [] for f in ITEM_KINDS}
    by_kind = {v: k for k, v in ITEM_KINDS.items()}
    for it in sorted(d.items, key=lambda i: (i.kind, i.position)):
        items[by_kind[it.kind]].append(it.text)
    primary = [m.alert_id for m in g.members if not m.is_duplicate]
    dupes = [m.alert_id for m in g.members if m.is_duplicate]
    return ReviewedDecision(
        group_id=g.group_key, alert_ids=primary + dupes, severity=d.severity, disposition=d.disposition,
        confidence=d.confidence, summary=d.summary, needs_human_review=d.needs_human_review,
        triaged_by=d.triaged_by, review=_review_model(d.reviews[-1] if d.reviews else None), **items,
    )


def get_run(run_id: str) -> TriageRun:
    with session_scope() as s:
        row = _load_run(s, run_id)
        groups = sorted(row.groups, key=lambda g: g.decision.queue_position)
        alerts: dict[str, Alert] = {}
        group_models = []
        for g in sorted(row.groups, key=lambda g: g.group_key):
            members = [m for m in g.members if not m.is_duplicate]
            for m in g.members:
                alerts.setdefault(m.alert_id, _alert_to_model(m.alert))
            group_models.append(AlertGroup(
                group_id=g.group_key, reason=g.reason,
                alert_ids=[m.alert_id for m in members],
                duplicate_ids=[m.alert_id for m in g.members if m.is_duplicate],
                alerts=[alerts[m.alert_id] for m in members]))
        return TriageRun(
            run_id=row.id, mode=row.mode, started_at=_iso(row.started_at),
            alerts=sorted(alerts.values(), key=lambda a: a.timestamp),
            groups=group_models,
            decisions=[_decision_model(g) for g in groups],
            trace=[{"group": t.group_key, "step": t.step, "tool": t.tool, "input": t.input, "result": t.result}
                   for t in row.tool_calls],
        )


def list_runs(limit: int = 20, offset: int = 0) -> dict:
    """Run summaries, newest first. needs_review counts flagged decisions not yet reviewed."""
    with session_scope() as s:
        total = s.scalar(select(func.count()).select_from(TriageRunRow))
        reviewed = exists().where(ReviewRow.decision_id == DecisionRow.id)
        per_run = (select(
                AlertGroupRow.run_id,
                func.count(DecisionRow.id).label("groups"),
                func.sum(case((and_(DecisionRow.needs_human_review, ~reviewed), 1), else_=0)).label("pending"),
                func.sum(case((reviewed, 1), else_=0)).label("reviewed"))
            .join(DecisionRow, DecisionRow.group_id == AlertGroupRow.id)
            .group_by(AlertGroupRow.run_id).subquery())
        rows = s.execute(
            select(TriageRunRow, per_run.c.groups, per_run.c.pending, per_run.c.reviewed)
            .outerjoin(per_run, per_run.c.run_id == TriageRunRow.id)
            .order_by(TriageRunRow.started_at.desc(), TriageRunRow.finished_at.desc())
            .limit(limit).offset(offset)).all()
        return {"total": total, "items": [
            {"run_id": r.id, "mode": r.mode, "model": r.model, "started_at": _iso(r.started_at),
             "alert_count": r.alert_count, "group_count": groups or 0,
             "needs_review": int(pending or 0), "reviewed": int(done or 0)}
            for r, groups, pending, done in rows]}


# ---------------------------------------------------------------- reviews
def add_review(run_id: str, group_key: str, action: str, analyst: str,
               disposition: Disposition | None, severity: Severity | None, note: str) -> ReviewedDecision:
    with session_scope() as s:
        g = s.scalar(
            select(AlertGroupRow).where(AlertGroupRow.run_id == run_id, AlertGroupRow.group_key == group_key)
            .options(selectinload(AlertGroupRow.members),
                     selectinload(AlertGroupRow.decision).selectinload(DecisionRow.items),
                     selectinload(AlertGroupRow.decision).selectinload(DecisionRow.reviews)))
        if g is None:
            if s.get(TriageRunRow, run_id) is None:
                raise NotFound("run not found")
            raise NotFound("decision not found")
        d = g.decision
        d.reviews.append(ReviewRow(action=action, analyst=analyst,
                                   disposition=disposition or d.disposition,
                                   severity=severity or d.severity, note=note))
        s.flush()
        return _decision_model(g)


def list_feedback(limit: int = 100) -> list[dict]:
    """Analyst overrides, newest first: the signal to feed back into history and evals."""
    with session_scope() as s:
        rows = s.execute(
            select(ReviewRow, DecisionRow, AlertGroupRow)
            .join(DecisionRow, ReviewRow.decision_id == DecisionRow.id)
            .join(AlertGroupRow, DecisionRow.group_id == AlertGroupRow.id)
            .where(ReviewRow.action == "override")
            .order_by(ReviewRow.reviewed_at.desc(), ReviewRow.id.desc()).limit(limit)).all()
        return [{"run_id": g.run_id, "group_id": g.group_key,
                 "agent": {"disposition": d.disposition.value, "severity": d.severity.value,
                           "confidence": d.confidence, "triaged_by": d.triaged_by},
                 "analyst": _review_model(r).model_dump(mode="json")}
                for r, d, g in rows]
