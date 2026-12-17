"""Settings, read from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def database_url() -> str:
    """SQLite file in backend/ by default. For Postgres, set e.g.
    DATABASE_URL=postgresql+psycopg://signal:secret@localhost:5432/signal_desk"""
    url = os.getenv("DATABASE_URL") or f"sqlite:///{BACKEND_DIR / 'signal_desk.db'}"
    # Accept the common postgres:// form and use the psycopg 3 driver.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url
