"""Rules-based triager used when no API key is set (demos, CI, outages).

It uses the same tools and guardrails as the Claude agent, so the pipeline,
UI and tests behave identically; only the reasoning is simpler.
"""
from __future__ import annotations

from . import store
from .guardrails import apply_guardrails
from .models import AlertGroup, Disposition, Severity, TriageDecision

INDICATOR_KEYS = ("domain", "ip", "hash")


def triage_offline(group: AlertGroup, trace: list[dict] | None = None) -> TriageDecision:
    """Rules-based triage. If `trace` is given, each lookup is appended to it
    in the same shape the Claude agent uses, so the UI can show both alike."""
    evidence, rationale, actions = [], [], []

    def log(tool: str, inp: dict, result) -> None:
        if trace is not None:
            trace.append({"group": group.group_id, "step": len(trace), "tool": tool,
                          "input": inp, "result": result})

    malicious: list[str] = []
    prior: list[str] = []

    for a in group.alerts:
        for k in INDICATOR_KEYS:
            v = a.indicators.get(k)
            if not v:
                continue
            rep = store.get_reputation(v)
            log("check_reputation", {"indicator": v}, rep)
            evidence.append(f"check_reputation: {v} -> {rep['verdict']} (score {rep['score']})")
            if rep["verdict"] == "malicious" and v not in malicious:
                malicious.append(v)
        hist = store.get_history(a.rule, a.host, a.user, a.indicators.get("domain"))
        log("get_disposition_history", {"rule": a.rule, "host": a.host, "user": a.user}, hist)
        for h in hist:
            evidence.append(f"get_disposition_history: {a.rule} -> {h['disposition']} x{h['count']} ({h['note']})")
            prior.append(h["disposition"])
        asset = store.get_asset(a.host) if a.host else None
        if a.host:
            log("lookup_asset", {"host": a.host}, asset)
        if asset:
            evidence.append(f"lookup_asset: {a.host} criticality={asset['criticality']}")

    vendor_max = max((a.vendor_severity for a in group.alerts), key=lambda s: list(Severity).index(s))

    if malicious:
        sev = Severity.critical if vendor_max == Severity.critical else Severity.high
        disp, conf = Disposition.escalate, 0.85
        rationale.append(f"Malicious indicators confirmed by threat intel: {', '.join(malicious)}.")
        actions += ["Isolate affected host(s)", "Block indicators at proxy/firewall", "Open incident"]
    elif prior:
        sev, conf = Severity.low, 0.9
        disp = Disposition(max(set(prior), key=prior.count))
        rationale.append("Matches a recurring, previously-closed pattern for the same entity.")
        actions.append("Consider a tuning exception for this rule/entity pair")
    else:
        sev, disp, conf = vendor_max, Disposition.investigate, 0.5
        rationale.append("No confirming intel or history; needs analyst review.")

    first = group.alerts[0]
    decision = apply_guardrails(group, TriageDecision(
        group_id=group.group_id,
        alert_ids=group.alert_ids + group.duplicate_ids,
        severity=sev, disposition=disp, confidence=conf,
        summary=f"{first.rule} on {first.host or first.user}: {disp.value.replace('_', ' ')}.",
        rationale=rationale, evidence=evidence, recommended_actions=actions,
        triaged_by="offline-rules",
    ))
    log("submit_triage", {"severity": decision.severity.value, "disposition": decision.disposition.value,
                          "confidence": decision.confidence}, None)
    return decision
