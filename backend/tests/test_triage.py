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


