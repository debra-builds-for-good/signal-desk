import QueueItem from "./QueueItem.jsx";

const FILTERS = [
  { id: "review", label: "Needs review" },
  { id: "auto", label: "Auto-closed" },
  { id: "done", label: "Reviewed" },
  { id: "all", label: "All" },
];

export default function TriageQueue({ run, items, filter, onFilter, selectedId, onSelect, running, alertCount }) {
  return (
    <section className="pane pane-queue" aria-labelledby="queue-h">
      <h2 id="queue-h">Triage queue</h2>
      {run && (
        <div className="tabs" role="tablist" aria-label="Filter queue">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              role="tab"
              aria-selected={filter === f.id}
              className={`tab ${filter === f.id ? "is-active" : ""}`}
              onClick={() => onFilter(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>
      )}

      {!run && (
        <div className="empty">
          <p>{running ? "Grouping and investigating alerts…" : `Run triage to group and score the ${alertCount} incoming alerts.`}</p>
          {!running && <p className="muted">Decisions the guardrails flag will land here first.</p>}
        </div>
      )}

      {run && items.length === 0 && (
        <div className="empty">
          <p>{filter === "review" ? "Nothing left to review in this run." : "No groups match this filter."}</p>
        </div>
      )}

      <ul className="queue" role="listbox" aria-label="Alert groups">
        {items.map((d) => (
          <QueueItem key={d.group_id} decision={d} selected={d.group_id === selectedId} onSelect={onSelect} />
        ))}
      </ul>
      {run && items.length > 1 && <p className="kbd-hint">Press j and k to move through the queue</p>}
    </section>
  );
}
