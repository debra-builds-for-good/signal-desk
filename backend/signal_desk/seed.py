"""Load the bundled data (signal_desk/data/*.json) into the database.

Idempotent: rows are upserted by primary key, so running it twice is safe.
Disposition history has no natural key, so it is replaced as a whole set.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from sqlalchemy import delete

from .db import session_scope
from .models import Alert
from .orm import Asset, DirectoryUser, DispositionHistory, ThreatIntel, ThreatIntelTag
from .repository import upsert_alerts

DATA_DIR = Path(__file__).parent / "data"


def seed(data_dir: Path = DATA_DIR) -> dict[str, int]:
    ctx = json.loads((data_dir / "context.json").read_text())
    alerts = [Alert(**a) for a in json.loads((data_dir / "alerts.json").read_text())]

    with session_scope() as s:
        for host, a in ctx["assets"].items():
            s.merge(Asset(hostname=host, owner=a.get("owner"), department=a.get("department"),
                          criticality=a.get("criticality", "medium"), os=a.get("os"), notes=a.get("notes")))
        for name, u in ctx["users"].items():
            s.merge(DirectoryUser(username=name, title=u.get("title"), privileged=bool(u.get("privileged")),
                                  location=u.get("location"), notes=u.get("notes")))
        for ind, t in ctx["threat_intel"].items():
            row = s.get(ThreatIntel, ind) or ThreatIntel(indicator=ind)
            row.verdict, row.score = t["verdict"], t.get("score")
            row.first_seen = date.fromisoformat(t["first_seen"]) if t.get("first_seen") else None
            wanted = set(t.get("tags", []))
            row.tags = [x for x in row.tags if x.tag in wanted]          # keep existing rows (same PK)
            row.tags += [ThreatIntelTag(tag=tag) for tag in sorted(wanted - {x.tag for x in row.tags})]
            s.add(row)
        s.execute(delete(DispositionHistory))
        for h in ctx["history"]:
            s.add(DispositionHistory(rule=h["rule"], host=h.get("host"), username=h.get("user"),
                                     domain=h.get("domain"), disposition=h["disposition"],
                                     case_count=h.get("count", 1), note=h.get("note")))

    upsert_alerts(alerts)
    return {"assets": len(ctx["assets"]), "directory_users": len(ctx["users"]),
            "threat_intel": len(ctx["threat_intel"]), "disposition_history": len(ctx["history"]),
            "alerts": len(alerts)}
