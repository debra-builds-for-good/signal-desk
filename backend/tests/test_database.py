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


