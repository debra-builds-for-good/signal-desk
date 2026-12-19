"""REST API for the Signal Desk React app.

Dev:  uvicorn signal_desk.api:app --reload --port 8000   (React dev server proxies /api here)
Prod: build the frontend (npm run build); this app then serves it at /
Needs a migrated database first: python -m signal_desk.db init
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import db, repository
from .agent import DEFAULT_MODEL
from .guardrails import AUTO_CLOSE_MIN_CONFIDENCE
from .models import Alert, Disposition, ReviewedDecision, Severity, TriageRun
from .pipeline import llm_available, run_triage

log = logging.getLogger("signal_desk.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        if not db.is_ready():
            log.error("Database is not migrated. Run: python -m signal_desk.db init")
    except SQLAlchemyError as e:
        log.error("Can't connect to the database: %s", e)
    yield
    db.get_engine().dispose()


app = FastAPI(title="Signal Desk Triage API", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("SIGNAL_DESK_CORS", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(repository.NotFound)
async def _not_found(_: Request, e: repository.NotFound):
    return JSONResponse(status_code=404, content={"detail": str(e)})


@app.exception_handler(SQLAlchemyError)
async def _db_error(_: Request, e: SQLAlchemyError):
    log.exception("Database error")
    return JSONResponse(status_code=503, content={
        "detail": "The database is unavailable or not set up. Run: python -m signal_desk.db init"})


class TriageRequest(BaseModel):
    alert_ids: list[str] | None = None  # triage these stored alerts
    alerts: list[Alert] | None = None   # or ingest and triage these
    offline: bool = False               # force rules-based triage


class ReviewRequest(BaseModel):
    action: str = Field(pattern="^(accept|override)$")
    analyst: str = Field("analyst", min_length=1, max_length=255)
    disposition: Disposition | None = None
    severity: Severity | None = None
    note: str = Field("", max_length=4000)


@app.get("/api/health")
def health() -> dict:
    try:
        with db.get_engine().connect() as c:
            c.execute(text("SELECT 1"))
        db_status = "ready" if db.is_ready() else "not migrated"
    except SQLAlchemyError:
        db_status = "unreachable"
    return {"ok": db_status == "ready", "database": db_status,
            "database_backend": db.get_engine().dialect.name,
            "llm_available": llm_available(), "model": DEFAULT_MODEL,
            "auto_close_min_confidence": AUTO_CLOSE_MIN_CONFIDENCE}


@app.get("/api/alerts", response_model=list[Alert])
def alerts(limit: int = Query(500, ge=1, le=5000)) -> list[Alert]:
    return repository.list_alerts(limit=limit)


@app.post("/api/alerts", status_code=201)
def ingest_alerts(alerts: list[Alert]) -> dict:
    """Add or update alerts (upsert by id)."""
    return {"upserted": repository.upsert_alerts(alerts)}


@app.post("/api/triage", response_model=TriageRun)
def triage(req: TriageRequest) -> TriageRun:
    if req.alerts:
        repository.upsert_alerts(req.alerts)
        ids = [a.id for a in req.alerts]
    else:
        ids = req.alert_ids
    alerts = repository.list_alerts(ids=ids)
    if not alerts:
        raise HTTPException(422, "There are no alerts to triage. Add some with POST /api/alerts.")
    run = run_triage(alerts, use_llm=False if req.offline else None)
    repository.save_run(run, model=DEFAULT_MODEL if run.mode == "claude" else None)
    return repository.get_run(run.run_id)


@app.get("/api/runs")
def runs(limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0)) -> dict:
    return repository.list_runs(limit=limit, offset=offset)


@app.get("/api/runs/latest", response_model=TriageRun | None)
def latest_run() -> TriageRun | None:
    items = repository.list_runs(limit=1)["items"]
    return repository.get_run(items[0]["run_id"]) if items else None


@app.get("/api/runs/{run_id}", response_model=TriageRun)
def get_run(run_id: str) -> TriageRun:
    return repository.get_run(run_id)


@app.post("/api/runs/{run_id}/decisions/{group_id}/review", response_model=ReviewedDecision)
def review(run_id: str, group_id: str, req: ReviewRequest) -> ReviewedDecision:
    if req.action == "override" and not (req.disposition or req.severity):
        raise HTTPException(422, "An override needs a new disposition or severity.")
    return repository.add_review(run_id, group_id, req.action, req.analyst.strip(),
                                 req.disposition if req.action == "override" else None,
                                 req.severity if req.action == "override" else None,
                                 req.note.strip())


@app.get("/api/feedback")
def feedback(limit: int = Query(100, ge=1, le=1000)) -> list[dict]:
    return repository.list_feedback(limit)


# Serve the built React app (frontend/dist) if it exists.
DIST = Path(os.getenv("SIGNAL_DESK_FRONTEND", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (DIST / path).resolve()
        inside = DIST.resolve() in f.parents
        return FileResponse(f if path and inside and f.is_file() else DIST / "index.html")
