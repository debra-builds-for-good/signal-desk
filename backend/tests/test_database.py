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


def test_reviews_are_append_only_and_latest_wins():
    run = client.post("/api/triage", json={"offline": True}).json()
    gid = run["decisions"][0]["group_id"]
    url = f"/api/runs/{run['run_id']}/decisions/{gid}/review"
    client.post(url, json={"action": "accept", "analyst": "sam"})
    r = client.post(url, json={"action": "override", "analyst": "lee", "severity": "medium", "note": "scoped"}).json()
    assert r["review"]["analyst"] == "lee" and r["review"]["severity"] == "medium"
    assert client.get(f"/api/runs/{run['run_id']}").json()["decisions"][0]["review"]["analyst"] == "lee"
    with db.session_scope() as s:
        n = s.scalar(select(func.count()).select_from(ReviewRow).join(DecisionRow)
                     .where(ReviewRow.decision_id == DecisionRow.id))
    assert n >= 2
    summary = next(r for r in client.get("/api/runs").json()["items"] if r["run_id"] == run["run_id"])
    assert summary["needs_review"] == 1 and summary["reviewed"] == 1
    fb = client.get("/api/feedback").json()[0]
    assert fb["group_id"] == gid and fb["agent"]["severity"] != "medium"


def test_ingest_then_triage_selected_alerts():
    new = {"id": "ALR-9001", "source": "EDR", "rule": "Mimikatz Detected", "vendor_severity": "critical",
           "timestamp": "2026-12-01T10:00:00Z", "host": "DC-01", "user": "SYSTEM",
           "indicators": {"process": "mimikatz.exe"}, "description": "Credential dumping tool"}
    assert client.post("/api/alerts", json=[new]).status_code == 201
    run = client.post("/api/triage", json={"alert_ids": ["ALR-9001"], "offline": True}).json()
    d = run["decisions"][0]
    assert d["alert_ids"] == ["ALR-9001"] and d["needs_human_review"]
    assert client.post("/api/triage", json={"alert_ids": ["NOPE"]}).status_code == 404


def test_api_errors():
    assert client.get("/api/runs/does-not-exist").status_code == 404
    run = client.post("/api/triage", json={"offline": True}).json()
    bad = client.post(f"/api/runs/{run['run_id']}/decisions/GRP-999/review", json={"action": "accept"})
    assert bad.status_code == 404
    assert client.post(f"/api/runs/{run['run_id']}/decisions/GRP-001/review",
                       json={"action": "delete"}).status_code == 422


def test_constraints_are_enforced():
    client.post("/api/triage", json={"offline": True})
    with pytest.raises(IntegrityError):          # foreign key: member must reference a real alert
        with db.session_scope() as s:
            s.add(GroupMember(group_id=1, alert_id="NO-SUCH-ALERT"))
    with pytest.raises(IntegrityError):          # check: confidence must be 0..1
        with db.session_scope() as s:
            d = s.scalars(select(DecisionRow).limit(1)).one()
            d.confidence = 1.7
    with pytest.raises(Exception):               # enum: severity must be a known value
        with db.session_scope() as s:
            a = s.get(AlertRow, "ALR-1001")
            a.vendor_severity = "apocalyptic"
