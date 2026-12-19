import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api.js";
import TopBar from "./components/TopBar.jsx";
import RunSummary from "./components/RunSummary.jsx";
import AlertList from "./components/AlertList.jsx";
import TriageQueue from "./components/TriageQueue.jsx";
import DecisionDetail from "./components/DecisionDetail.jsx";

export default function App() {
  const [health, setHealth] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [run, setRun] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [filter, setFilter] = useState("review");
  const [offline, setOffline] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState({ total: 0, items: [] });

  const showRun = useCallback((r, keepSelection = false) => {
    setRun(r);
    if (!r) return;
    setFilter("review");
    if (!keepSelection) setSelectedId(r.decisions.find((d) => d.needs_human_review && !d.review)?.group_id ?? r.decisions[0]?.group_id ?? null);
  }, []);

  const refreshHistory = useCallback(() => api.runs(20).then(setHistory).catch(() => {}), []);

  useEffect(() => {
    api.health()
      .then(async (h) => {
        setHealth(h);
        if (!h.llm_available) setOffline(true);
        if (h.database !== "ready") {
          setError(h.database === "not migrated"
            ? "The database isn't set up yet. Run: python -m signal_desk.db init (npm start does this for you)."
            : "The backend can't reach its database. Check DATABASE_URL and that the database server is running.");
          return;
        }
        const [a, latest] = await Promise.all([api.alerts(), api.latestRun()]);
        setAlerts(a);
        showRun(latest);
        refreshHistory();
      })
      .catch((e) => setError(`Can't reach the triage service: ${e.message}. Start the backend on port 8000.`));
  }, [showRun, refreshHistory]);

  const openRun = useCallback(async (runId) => {
    setError(null);
    try {
      showRun(await api.run(runId));
    } catch (e) {
      setError(`Couldn't open that run: ${e.message}`);
    }
  }, [showRun]);

  const runTriage = useCallback(async () => {
    setRunning(true);
    setError(null);
    try {
      showRun(await api.triage({ offline }));
      refreshHistory();
    } catch (e) {
      setError(`Triage failed: ${e.message}`);
    } finally {
      setRunning(false);
    }
  }, [offline, showRun, refreshHistory]);

  const submitReview = useCallback(
    async (groupId, body) => {
      const updated = await api.review(run.run_id, groupId, body);
      setRun((r) => ({
        ...r,
        decisions: r.decisions.map((d) => (d.group_id === groupId ? updated : d)),
      }));
      refreshHistory();
    },
    [run, refreshHistory]
  );

  const visible = useMemo(() => {
    if (!run) return [];
    return run.decisions.filter((d) =>
      filter === "review" ? d.needs_human_review && !d.review
        : filter === "auto" ? !d.needs_human_review
        : filter === "done" ? !!d.review
        : true
    );
  }, [run, filter]);

  const selected = run?.decisions.find((d) => d.group_id === selectedId) ?? null;
  const group = run?.groups.find((g) => g.group_id === selectedId) ?? null;
  const trace = run?.trace.filter((t) => t.group === selectedId) ?? [];

  // j / k to move through the visible queue.
  useEffect(() => {
    const onKey = (e) => {
      if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
      if (e.key !== "j" && e.key !== "k") return;
      const i = visible.findIndex((d) => d.group_id === selectedId);
      const next = visible[Math.max(0, Math.min(visible.length - 1, i + (e.key === "j" ? 1 : -1)))];
      if (next) setSelectedId(next.group_id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, selectedId]);

  return (
    <div className="app">
      <TopBar
        health={health}
        offline={offline}
        onOfflineChange={setOffline}
        onRun={runTriage}
        running={running}
        hasRun={!!run}
      />
      {error && <p className="banner" role="alert">{error}</p>}
      {run && <RunSummary run={run} history={history} onOpenRun={openRun} />}

      <main className="panes">
        <AlertList
          alerts={run?.alerts ?? alerts}
          highlight={new Set(selected?.alert_ids ?? [])}
          onPick={(id) => {
            const d = run?.decisions.find((x) => x.alert_ids.includes(id));
            if (d) { setFilter("all"); setSelectedId(d.group_id); }
          }}
        />
        <TriageQueue
          run={run}
          items={visible}
          filter={filter}
          onFilter={setFilter}
          selectedId={selectedId}
          onSelect={setSelectedId}
          running={running}
          alertCount={alerts.length}
        />
        <DecisionDetail
          key={selectedId}
          decision={selected}
          group={group}
          trace={trace}
          threshold={health?.auto_close_min_confidence}
          onReview={submitReview}
        />
      </main>
    </div>
  );
}
