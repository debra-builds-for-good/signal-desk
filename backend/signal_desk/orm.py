"""Relational schema (SQLAlchemy 2.0 ORM).

Three areas:
  Reference data   assets, directory_users, threat_intel(+tags), disposition_history
                   The context the agent's read-only tools look up. Replace or sync
                   from CMDB / IdP / threat intel / SOAR in production.
  Alerts           alerts, alert_indicators
  Triage results   triage_runs -> alert_groups -> group_members
                                -> triage_decisions -> decision_items, reviews
                                -> tool_calls (audit log of every agent lookup)

Changes to this file need a migration: `alembic revision --autogenerate -m "..."`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, Enum, Float, ForeignKey,
                        Index, Integer, MetaData, String, Text, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .models import Disposition, Severity

# Stable constraint names so migrations work the same on SQLite and Postgres.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _enum(cls, name: str):
    # Stored as VARCHAR + CHECK constraint: portable, and easy to extend in a migration.
    return Enum(cls, name=name, native_enum=False, create_constraint=True,
                values_callable=lambda e: [m.value for m in e], length=32)


SeverityCol = lambda: _enum(Severity, "severity")          # noqa: E731
DispositionCol = lambda: _enum(Disposition, "disposition")  # noqa: E731
TS = DateTime(timezone=True)


# ---------------------------------------------------------------- reference data
class Asset(Base):
    __tablename__ = "assets"
    hostname: Mapped[str] = mapped_column(String(255), primary_key=True)
    owner: Mapped[str | None] = mapped_column(String(255))
    department: Mapped[str | None] = mapped_column(String(255))
    criticality: Mapped[Severity] = mapped_column(SeverityCol(), default=Severity.medium)
    os: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class DirectoryUser(Base):
    __tablename__ = "directory_users"
    username: Mapped[str] = mapped_column(String(255), primary_key=True)
    title: Mapped[str | None] = mapped_column(String(255))
    privileged: Mapped[bool] = mapped_column(Boolean, default=False)
    location: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class ThreatIntel(Base):
    __tablename__ = "threat_intel"
    indicator: Mapped[str] = mapped_column(String(512), primary_key=True)
    verdict: Mapped[str] = mapped_column(String(32))
    score: Mapped[int | None] = mapped_column(Integer)
    first_seen: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)
    tags: Mapped[list["ThreatIntelTag"]] = relationship(
        back_populates="intel", cascade="all, delete-orphan", order_by="ThreatIntelTag.tag")
    __table_args__ = (
        CheckConstraint("verdict IN ('malicious','suspicious','benign','internal','allowlisted','unknown')",
                        name="verdict"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 100)", name="score_range"),
    )


class ThreatIntelTag(Base):
    __tablename__ = "threat_intel_tags"
    indicator: Mapped[str] = mapped_column(ForeignKey("threat_intel.indicator", ondelete="CASCADE"),
                                           primary_key=True)
    tag: Mapped[str] = mapped_column(String(64), primary_key=True)
    intel: Mapped[ThreatIntel] = relationship(back_populates="tags")


class DispositionHistory(Base):
    """How analysts closed past alerts. NULL host/user/domain means 'any'."""
    __tablename__ = "disposition_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule: Mapped[str] = mapped_column(String(255), index=True)
    host: Mapped[str | None] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(255))
    domain: Mapped[str | None] = mapped_column(String(512))
    disposition: Mapped[Disposition] = mapped_column(DispositionCol())
    case_count: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (CheckConstraint("case_count >= 1", name="case_count_positive"),)


# ---------------------------------------------------------------- alerts
class AlertRow(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(64))
    rule: Mapped[str] = mapped_column(String(255), index=True)
    vendor_severity: Mapped[Severity] = mapped_column(SeverityCol())
    occurred_at: Mapped[datetime] = mapped_column(TS, index=True)
    host: Mapped[str | None] = mapped_column(String(255), index=True)
    username: Mapped[str | None] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    ingested_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    indicators: Mapped[list["AlertIndicator"]] = relationship(
        back_populates="alert", cascade="all, delete-orphan", order_by="AlertIndicator.position")


class AlertIndicator(Base):
    """One key/value per row (domain, ip, hash, process, cmdline, ...), so you can
    pivot: 'every alert that touched cdn-update-sync.top'."""
    __tablename__ = "alert_indicators"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text)
    is_json: Mapped[bool] = mapped_column(Boolean, default=False)  # non-string values (numbers, lists) are JSON-encoded
    position: Mapped[int] = mapped_column(Integer, default=0)
    alert: Mapped[AlertRow] = relationship(back_populates="indicators")
    __table_args__ = (
        UniqueConstraint("alert_id", "key", name="uq_alert_indicators_alert_key"),
        Index("ix_alert_indicators_key_value", "key", "value"),
    )


# ---------------------------------------------------------------- triage results
class TriageRunRow(Base):
    __tablename__ = "triage_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16))
    model: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(TS)
    alert_count: Mapped[int] = mapped_column(Integer, default=0)
    groups: Mapped[list["AlertGroupRow"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="AlertGroupRow.group_key")
    tool_calls: Mapped[list["ToolCallRow"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="ToolCallRow.id")
    __table_args__ = (CheckConstraint("mode IN ('claude','offline')", name="mode"),)


class AlertGroupRow(Base):
    __tablename__ = "alert_groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("triage_runs.id", ondelete="CASCADE"), index=True)
    group_key: Mapped[str] = mapped_column(String(32))           # GRP-001, unique within a run
    reason: Mapped[str] = mapped_column(Text)
    run: Mapped[TriageRunRow] = relationship(back_populates="groups")
    members: Mapped[list["GroupMember"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="GroupMember.position")
    decision: Mapped["DecisionRow | None"] = relationship(
        back_populates="group", cascade="all, delete-orphan", uselist=False)
    __table_args__ = (UniqueConstraint("run_id", "group_key", name="uq_alert_groups_run_key"),)


class GroupMember(Base):
    __tablename__ = "group_members"
    group_id: Mapped[int] = mapped_column(ForeignKey("alert_groups.id", ondelete="CASCADE"), primary_key=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id", ondelete="RESTRICT"), primary_key=True, index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    group: Mapped[AlertGroupRow] = relationship(back_populates="members")
    alert: Mapped[AlertRow] = relationship()


class DecisionRow(Base):
    __tablename__ = "triage_decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("alert_groups.id", ondelete="CASCADE"), unique=True)
    severity: Mapped[Severity] = mapped_column(SeverityCol())
    disposition: Mapped[Disposition] = mapped_column(DispositionCol(), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    summary: Mapped[str] = mapped_column(Text)
    needs_human_review: Mapped[bool] = mapped_column(Boolean, index=True)
    triaged_by: Mapped[str] = mapped_column(String(128))
    queue_position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    group: Mapped[AlertGroupRow] = relationship(back_populates="decision")
    items: Mapped[list["DecisionItem"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan",
        order_by="(DecisionItem.kind, DecisionItem.position)")
    reviews: Mapped[list["ReviewRow"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan", order_by="ReviewRow.id")
    __table_args__ = (CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),)


class DecisionItem(Base):
    """Ordered text lines that belong to a decision."""
    __tablename__ = "decision_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("triage_decisions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    decision: Mapped[DecisionRow] = relationship(back_populates="items")
    __table_args__ = (
        CheckConstraint("kind IN ('rationale','evidence','action','guardrail')", name="kind"),
    )


class ReviewRow(Base):
    """Append-only: every accept/override is kept. The latest one is current."""
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("triage_decisions.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(16))
    analyst: Mapped[str] = mapped_column(String(255))
    disposition: Mapped[Disposition] = mapped_column(DispositionCol())
    severity: Mapped[Severity] = mapped_column(SeverityCol())
    note: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    decision: Mapped[DecisionRow] = relationship(back_populates="reviews")
    __table_args__ = (CheckConstraint("action IN ('accept','override')", name="action"),)


class ToolCallRow(Base):
    """Audit log: every lookup the agent made, with its input and result."""
    __tablename__ = "tool_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("triage_runs.id", ondelete="CASCADE"), index=True)
    group_key: Mapped[str] = mapped_column(String(32))
    step: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(64))
    input: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | list | str | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    run: Mapped[TriageRunRow] = relationship(back_populates="tool_calls")
