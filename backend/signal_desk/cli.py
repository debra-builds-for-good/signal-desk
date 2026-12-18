"""Command line: python -m signal_desk.cli [--alerts file.json] [--offline] [--json] [-v]

Without --alerts, triages the alerts stored in the database. Results are printed, not saved.
"""
from __future__ import annotations

import argparse
import json

from .pipeline import triage_alerts
from .store import load_alerts

ICON = {"escalate": "🔴", "investigate": "🟠", "benign_true_positive": "🟢", "false_positive": "⚪"}


def main() -> None:
    p = argparse.ArgumentParser(description="Signal Desk auto-triage")
    p.add_argument("--alerts", help="Path to alerts JSON (default: bundled mock data)")
    p.add_argument("--offline", action="store_true", help="Use rules-based triage, no API calls")
    p.add_argument("--json", action="store_true", help="Print decisions as JSON")
    p.add_argument("-v", "--verbose", action="store_true", help="Show agent tool calls")
    args = p.parse_args()

    if not args.alerts:
        from . import db
        if not db.is_ready():
            print("Setting up the database (first run)...")
            db.init()
    alerts = load_alerts(args.alerts)
    decisions = triage_alerts(alerts, use_llm=False if args.offline else None, verbose=args.verbose)

    if args.json:
        print(json.dumps([d.model_dump(mode="json") for d in decisions], indent=2))
        return

    print(f"\nSignal Desk triage: {len(alerts)} alerts -> {len(decisions)} groups\n")
    for d in decisions:
        flag = "REVIEW" if d.needs_human_review else "auto"
        print(f"{ICON[d.disposition.value]} {d.group_id} [{d.severity.value.upper()}] "
              f"{d.disposition.value} ({d.confidence:.0%}, {flag})  alerts: {', '.join(d.alert_ids)}")
        print(f"   {d.summary}")
        for r in d.rationale:
            print(f"   - {r}")
        for a in d.recommended_actions:
            print(f"   > {a}")
        for n in d.guardrail_notes:
            print(f"   ! guardrail: {n}")
        print()


if __name__ == "__main__":
    main()
