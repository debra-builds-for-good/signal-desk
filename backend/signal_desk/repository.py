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


