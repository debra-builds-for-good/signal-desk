# Signal Desk

An alert triage tool for SOC analysts. It has a **React** frontend and a **Python (FastAPI)** backend.
The backend groups related alerts and has Claude investigate each group with read-only lookups.
Claude proposes a severity and a disposition, and guardrails in the code decide what an analyst must review.
In the React app, analysts work the queue: they see the agent's reasoning, its evidence and every lookup it made, and then accept or override each decision.

```
signal-desk/
├── backend/            Python: FastAPI, triage agent, guardrails, tests
│   ├── alembic.ini, migrations/   database migrations (Alembic)
│   ├── signal_desk/
│   │   ├── api.py          REST API (+ serves the built React app)
│   │   ├── orm.py          relational schema (SQLAlchemy models)
│   │   ├── repository.py   saves/loads alerts, runs, decisions, reviews
│   │   ├── db.py           engine, sessions, `python -m signal_desk.db init|seed|reset`
│   │   ├── seed.py         loads the bundled data into the tables
│   │   ├── config.py       settings (DATABASE_URL)
│   │   ├── pipeline.py     alerts -> groups -> decisions (+ tool trace)
│   │   ├── agent.py        Claude tool-use loop
│   │   ├── offline.py      rules-based fallback (no API key needed)
│   │   ├── guardrails.py   policy rules on every decision
│   │   ├── grouping.py     dedupe + cluster related alerts
│   │   ├── tools.py        read-only tools the agent can call
│   │   ├── store.py        read-only lookups for the agent (SQL queries)
│   │   ├── models.py       Pydantic models shared by API and agent
│   │   └── data/           seed data (JSON)
│   └── tests/
└── frontend/           React + Vite
    └── src/
        ├── App.jsx         state, data loading, keyboard navigation
        ├── api.js          fetch client for the backend
        ├── labels.js       display names for severities, dispositions, tools
        └── components/
            ├── TopBar.jsx          engine switch + "Run triage"
            ├── RunSummary.jsx      what the run produced
            ├── AlertList.jsx       incoming alerts (highlights the selected group)
            ├── TriageQueue.jsx     filter tabs + queue
            ├── QueueItem.jsx       one group in the queue
            ├── DecisionDetail.jsx  reasoning, evidence, next steps
            ├── ConfidenceMeter.jsx confidence vs the auto-close guardrail
            ├── ToolTrace.jsx       every lookup the agent made
            ├── ReviewPanel.jsx     accept / override with a note
            └── SeverityTag.jsx
```

## Run it locally: one command

You need **Node 18+** (https://nodejs.org) and **Python 3.10+** (https://www.python.org/downloads/).
Unzip the project, open a terminal in the `signal-desk` folder and run:

```bash
npm start
```

The first run takes a minute or two. It creates a Python environment in `backend/.venv`, installs the packages,
and creates a SQLite database in `backend/signal_desk.db` with all the tables and the sample data.
After that it starts the backend (port 8000) and the frontend (port 5173) and opens **http://localhost:5173** in your browser.
Later runs start in a few seconds. Press **Ctrl+C** to stop both.

| Command | What it does |
|---|---|
| `npm start` | Sets up anything missing, runs both servers, opens the browser |
| `npm start -- --no-open` | Same, without opening a browser |
| `npm run setup` | Installs everything without starting the servers |
| `npm test` | Runs the backend and frontend tests |
| `npm run db:reset` | Deletes all data (runs, reviews, ingested alerts) and re-seeds the sample data |

To triage with Claude instead of the built-in rules, set your API key before `npm start`.
On macOS/Linux, run `export ANTHROPIC_API_KEY=sk-ant-...`. On Windows PowerShell, run `$env:ANTHROPIC_API_KEY="sk-ant-..."`.
If port 8000 or 5173 is taken, set `API_PORT` or `UI_PORT` to another port.

### Things to try

1. Click **Run triage**. The 7 alerts become 5 groups, and 2 of the groups need review.
2. Click a group in the queue to see its reasoning, evidence and confidence against the auto-close line.
3. Open **What the agent looked up** to see every lookup the agent made.
4. Type your name and **Accept** a decision, or **Override** it with a new disposition and a note. Overridden decisions appear under the **Reviewed** tab and at http://localhost:8000/api/feedback.
5. Click an alert on the left to jump to its group. Press **j** and **k** to move through the queue.

## Run it manually (two terminals)

This is the same as `npm start`, but with the two servers started by hand.

**1. Backend** (http://localhost:8000, API docs at http://localhost:8000/docs)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m signal_desk.db init                        # create tables + load sample data (safe to repeat)
export ANTHROPIC_API_KEY=sk-ant-...                 # optional. Without it, triage is rules-based
uvicorn signal_desk.api:app --reload --port 8000
```

**2. Frontend** (http://localhost:5173)

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server forwards `/api/*` requests to the backend, so you don't need any CORS setup in development.

## Run it (single server)

```bash
cd frontend && npm run build          # writes frontend/dist
cd ../backend && uvicorn signal_desk.api:app --port 8000
```

When `frontend/dist` exists, FastAPI serves the React app at `/` and the API under `/api`. Set `SIGNAL_DESK_FRONTEND`
to serve a build from somewhere else.

## API

Interactive docs: http://localhost:8000/docs

| Method | Path | What it does |
|---|---|---|
| GET  | `/api/health` | Status, database state and type, whether Claude is available, auto-close threshold |
| GET  | `/api/alerts` | Stored alerts (`?limit=`) |
| POST | `/api/alerts` | Add or update alerts (upsert by `id`) |
| POST | `/api/triage` | Triage all stored alerts, or `{"alert_ids": [...]}`, or ingest-and-triage `{"alerts": [...]}`. `"offline": true` forces rules. Saves and returns the run |
| GET  | `/api/runs` | Run history, newest first (`?limit=&offset=`), with counts to review and reviewed |
| GET  | `/api/runs/latest` | The most recent run, or `null` |
| GET  | `/api/runs/{run_id}` | One run: alerts, groups, decisions (with latest review) and tool trace |
| POST | `/api/runs/{run_id}/decisions/{group_id}/review` | `{"action": "accept" \| "override", "analyst", "disposition", "severity", "note"}` |
| GET  | `/api/feedback` | Analyst overrides next to the agent's original call, newest first |

## Database

Everything is stored in relational tables: SQLite by default, Postgres in production. The same code and
migrations run on both, and the test suite passes on SQLite and on Postgres 16.

**Use Postgres** by setting `DATABASE_URL` before `npm start` (or before `python -m signal_desk.db init` / `uvicorn`):

```bash
docker compose up -d     # optional: local Postgres 16 from docker-compose.yml
export DATABASE_URL=postgresql://signal:signal@localhost:5432/signal_desk
npm start                # migrates the empty database and loads the sample data
```

The database must exist already (`createdb signal_desk`). The tables are created for you.

**Schema** (14 tables, created by the migration in `backend/migrations/versions/`):

```mermaid
erDiagram
    alerts ||--o{ alert_indicators : has
    threat_intel ||--o{ threat_intel_tags : has
    triage_runs ||--o{ alert_groups : contains
    triage_runs ||--o{ tool_calls : logs
    alert_groups ||--o{ group_members : has
    alerts ||--o{ group_members : "is in"
    alert_groups ||--|| triage_decisions : gets
    triage_decisions ||--o{ decision_items : has
    triage_decisions ||--o{ reviews : "reviewed by"
```

| Area | Table | Holds |
|---|---|---|
| Reference data | `assets` | Hosts: owner, department, criticality, OS, notes (CMDB) |
| | `directory_users` | Users: title, privileged, location, notes (IdP/HR) |
| | `threat_intel`, `threat_intel_tags` | Indicator verdicts, scores, first seen, tags |
| | `disposition_history` | How analysts closed past alerts by rule (+ host/user/domain) |
| Alerts | `alerts` | One row per alert: source, rule, vendor severity, time, host, user |
| | `alert_indicators` | One row per indicator (domain, ip, hash, cmdline...), indexed by key and value for pivoting |
| Triage | `triage_runs` | Each run: mode (claude/offline), model, start and finish times |
| | `alert_groups`, `group_members` | Groups per run and the alerts in each (duplicates flagged) |
| | `triage_decisions` | Severity, disposition, confidence, summary, review flag, queue position |
| | `decision_items` | Ordered rationale, evidence, recommended actions and guardrail notes |
| | `tool_calls` | Audit log: every lookup the agent made, with input and result |
| | `reviews` | Append-only accept/override history. The latest review is the current one |

Integrity is enforced by the database itself, with foreign keys and check constraints on severities, dispositions,
confidence (0 to 1) and threat-intel scores.

**Database commands** (run in `backend/`; they use `DATABASE_URL` if it's set):

| Command | What it does |
|---|---|
| `python -m signal_desk.db init` | Apply migrations. Load sample data if the database is empty |
| `python -m signal_desk.db seed` | Re-load the sample data (upsert, keeps your runs and reviews) |
| `python -m signal_desk.db reset` | Delete everything and start fresh (asks first) |
| `alembic revision --autogenerate -m "..."` | After changing `orm.py`, create a migration. Review it, then `init` applies it |

## Tests

```bash
cd backend && pytest -q        # 14 tests: grouping, guardrails, Claude loop (scripted fake), API, persistence, constraints
TEST_DATABASE_URL=postgresql://user@localhost/signal_test pytest -q   # same suite on Postgres
cd frontend && npm test        # 5 tests: confidence meter, queue item, review panel
```

## Configuration

| Variable | Where | Default |
|---|---|---|
| `DATABASE_URL` | backend | SQLite file `backend/signal_desk.db`. Postgres: `postgresql://user:pass@host:5432/db` |
| `ANTHROPIC_API_KEY` | backend | unset, which gives rules-based triage |
| `SIGNAL_DESK_MODEL` | backend | `claude-sonnet-5-5` |
| `SIGNAL_DESK_MAX_STEPS` | backend | `8` model turns per group |
| `SIGNAL_DESK_CORS` | backend | `http://localhost:5173` (comma-separated origins) |
| `VITE_API_BASE` | frontend | empty, so the app uses the same origin or the dev proxy |
| `VITE_API_TARGET` | frontend dev | `http://localhost:8000` |

## Guardrails

The model proposes a decision and the code decides what needs a human:

1. Nothing rated critical by the vendor, or touching a critical asset, can be auto-closed. It is forced to `investigate`.
2. Lowering severity two or more levels below the vendor rating needs review.
3. Closing an alert (false positive or benign) with confidence below 0.85 needs review.
4. `escalate` and `investigate` always go to a person.
5. A decision with no cited evidence needs review.

The agent has no write or containment tools. It recommends actions and analysts take them.

## Plugging in real data

The agent's lookups (`backend/signal_desk/store.py`) read the reference tables. You have two options:

- **Sync the tables** from your CMDB, IdP, threat-intel platform and SOAR on a schedule (simplest, and keeps lookups fast and auditable).
- **Call live APIs** by replacing a function in `store.py`. Keep the return shapes the same.

Alerts come in through `POST /api/alerts` (or `{"alerts": [...]}` on `/api/triage`), for example from a SIEM webhook.
