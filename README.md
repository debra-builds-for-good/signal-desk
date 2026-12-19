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

