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

