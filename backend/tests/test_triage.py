"""Tests run fully offline. The Claude loop is exercised with a scripted fake client."""
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient

from signal_desk.agent import TriageAgent
from signal_desk.api import app
from signal_desk.grouping import group_alerts
from signal_desk.guardrails import apply_guardrails
from signal_desk.models import Disposition, Severity, TriageDecision
from signal_desk.pipeline import triage_alerts
from signal_desk.store import load_alerts


def _by_alert(decisions, alert_id):
    return next(d for d in decisions if alert_id in d.alert_ids)


def test_grouping_dedupes_and_links():
    groups = group_alerts(load_alerts())
    g = next(g for g in groups if "ALR-1001" in g.alert_ids)
    assert g.duplicate_ids == ["ALR-1002"]          # exact repeat folded
    assert "ALR-1003" in g.alert_ids                # proxy alert linked via host/domain
    assert len(groups) == 5                          # 7 alerts -> 5 groups


def test_offline_pipeline_dispositions():
    ds = triage_alerts(load_alerts(), use_llm=False)
    assert _by_alert(ds, "ALR-1001").disposition == Disposition.escalate
    assert _by_alert(ds, "ALR-1006").severity == Severity.critical
    assert _by_alert(ds, "ALR-1005").disposition == Disposition.benign_true_positive
    assert not _by_alert(ds, "ALR-1005").needs_human_review   # safe auto-close
    assert ds[0].needs_human_review                             # review items first


def test_guardrail_blocks_closing_critical():
    g = next(g for g in group_alerts(load_alerts()) if "ALR-1006" in g.alert_ids)
    d = TriageDecision(group_id=g.group_id, alert_ids=g.alert_ids, severity=Severity.low,
                       disposition=Disposition.false_positive, confidence=0.99,
                       summary="x", rationale=["x"], evidence=["x"])
    d = apply_guardrails(g, d)
    assert d.disposition == Disposition.investigate
    assert d.needs_human_review and len(d.guardrail_notes) == 2


class FakeClient:
    """Plays back a scripted Claude conversation: one tool call, then submit."""
    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return NS(content=[NS(type="tool_use", id="t1", name="check_reputation",
                                  input={"indicator": "cdn-update-sync.top"})])
        # Confirm the tool result came back to the model.
        assert "malicious" in kw["messages"][-1]["content"][0]["content"]
        return NS(content=[NS(type="tool_use", id="t2", name="submit_triage", input={
            "severity": "high", "disposition": "escalate", "confidence": 0.93,
            "summary": "Macro-launched PowerShell beaconing to known C2.",
            "rationale": ["Word spawned encoded PowerShell", "Domain is known C2"],
            "evidence": ["check_reputation: cdn-update-sync.top -> malicious 92"],
            "recommended_actions": ["Isolate FIN-LT-042"]})])


def test_agent_loop_with_fake_client():
    g = next(g for g in group_alerts(load_alerts()) if "ALR-1001" in g.alert_ids)
    agent = TriageAgent(client=FakeClient())
    d = agent.triage(g)
    assert d.disposition == Disposition.escalate and d.needs_human_review
    assert [t["tool"] for t in agent.trace] == ["check_reputation", "submit_triage"]


def test_api_offline_run():
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    assert len(c.get("/api/alerts").json()) == 7
    run = c.post("/api/triage", json={"offline": True}).json()
    assert run["mode"] == "offline"
    assert len(run["decisions"]) == 5 and len(run["groups"]) == 5
    assert any(t["tool"] == "check_reputation" for t in run["trace"])
    assert c.get(f"/api/runs/{run['run_id']}").status_code == 200


def test_api_review_accept_and_override():
    c = TestClient(app)
    run = c.post("/api/triage", json={"offline": True}).json()
    gid = run["decisions"][0]["group_id"]
    base = f"/api/runs/{run['run_id']}/decisions/{gid}/review"

    r = c.post(base, json={"action": "accept", "analyst": "sam"})
    assert r.status_code == 200 and r.json()["review"]["action"] == "accept"

    assert c.post(base, json={"action": "override"}).status_code == 422   # nothing changed
    r = c.post(base, json={"action": "override", "disposition": "false_positive", "note": "test box"})
    assert r.json()["review"]["disposition"] == "false_positive"
    assert r.json()["disposition"] != "false_positive"                    # agent's call is kept
    assert c.get("/api/feedback").json()[-1]["group_id"] == gid
    assert c.post(f"/api/runs/nope/decisions/{gid}/review", json={"action": "accept"}).status_code == 404
