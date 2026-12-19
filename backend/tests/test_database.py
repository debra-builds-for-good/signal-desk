"""Persistence: runs, reviews, ingestion and schema constraints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from signal_desk import db, repository, store
from signal_desk.api import app
from signal_desk.orm import (AlertIndicator, AlertRow, DecisionRow, DispositionHistory, GroupMember,
                             ReviewRow, ThreatIntel, ToolCallRow)
from signal_desk.seed import seed

client = TestClient(app)


def count(model):
    with db.session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_seeded_reference_data_matches_lookups():
    assert store.get_asset("DC-01")["criticality"] == "critical"
    assert store.get_user("m.chen")["title"] == "Regional Sales Director"
    rep = store.get_reputation("cdn-update-sync.top")
    assert rep["verdict"] == "malicious" and "c2" in rep["tags"] and rep["first_seen"] == "2026-11-14"
    assert store.get_reputation("never-seen.example")["verdict"] == "unknown"
    assert store.get_history("Port Scan Detected", host="SEC-SCAN-01")[0]["count"] == 41


def test_seed_is_idempotent():
    before = (count(AlertRow), count(AlertIndicator), count(ThreatIntel), count(DispositionHistory))
    seed()
    assert (count(AlertRow), count(AlertIndicator), count(ThreatIntel), count(DispositionHistory)) == before


def test_indicator_types_round_trip():
    a = next(a for a in repository.list_alerts() if "minutes_between" in a.indicators)
    assert isinstance(a.indicators["minutes_between"], int)


def test_run_is_persisted_and_reloads_identically():
    run = client.post("/api/triage", json={"offline": True}).json()
    again = client.get(f"/api/runs/{run['run_id']}").json()
    assert again == run
    assert client.get("/api/runs/latest").json()["run_id"] == run["run_id"]
    listing = client.get("/api/runs?limit=5").json()
    top = listing["items"][0]
    assert top["run_id"] == run["run_id"] and top["group_count"] == 5 and top["needs_review"] == 2
    with db.session_scope() as s:
        assert s.scalar(select(func.count()).select_from(ToolCallRow).where(ToolCallRow.run_id == run["run_id"])) == len(run["trace"])


