export default function TopBar({ health, offline, onOfflineChange, onRun, running, hasRun }) {
  const llm = health?.llm_available;
  return (
    <header className="topbar">
      <div className="brand">
        <h1>Signal Desk</h1>
        <p>Alert triage</p>
      </div>
      <div className="topbar-actions">
        <label className={`engine ${llm ? "" : "is-disabled"}`}>
          <input
            type="checkbox"
            checked={!offline}
            disabled={!llm}
            onChange={(e) => onOfflineChange(!e.target.checked)}
          />
          <span>
            {llm ? `Triage with Claude (${health.model})` : "Rules-based triage"}
          </span>
        </label>
        {health && !llm && (
          <span className="hint">Set ANTHROPIC_API_KEY on the backend to use Claude</span>
        )}
        <button className="btn-primary" onClick={onRun} disabled={running || !health}>
          {running ? "Triaging…" : hasRun ? "Run triage again" : "Run triage"}
        </button>
      </div>
    </header>
  );
}
