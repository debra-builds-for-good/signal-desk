"""Every test session gets its own throwaway SQLite database, migrated and seeded.
Set TEST_DATABASE_URL to run the suite against Postgres instead."""
import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.pop("ANTHROPIC_API_KEY", None)   # never call the real API from tests


@pytest.fixture(autouse=True)
def database():
    """A fresh, migrated, seeded database for each test, so tests can't affect each other."""
    from signal_desk import db
    db.reset_engine()
    db.drop_all()
    db.init()
    yield
    db.drop_all()
    db.reset_engine()
