import { time } from "../labels.js";

const when = (iso) => {
  const d = new Date(iso);
  const sameDay = d.toDateString() === new Date().toDateString();
  return sameDay ? time(iso) : `${d.toLocaleDateString([], { day: "numeric", month: "short" })}, ${time(iso)}`;
};

export default function RunSummary({ run, history, onOpenRun }) {
  const d = run.decisions;
  const review = d.filter((x) => x.needs_human_review && !x.review).length;
  const auto = d.filter((x) => !x.needs_human_review).length;
  const done = d.filter((x) => x.review).length;
  const folded = run.groups.reduce((n, g) => n + g.duplicate_ids.length, 0);
  const inList = history.items.some((h) => h.run_id === run.run_id);

  return (
    <section className="summary" aria-label="Run summary">
      <p className="summary-lead">
        <strong>{run.alerts.length} alerts</strong> became <strong>{d.length} groups</strong>
        {folded > 0 && <> ({folded} duplicate{folded > 1 ? "s" : ""} folded)</>}.{" "}
        <strong className={review ? "needs" : ""}>{review} need{review === 1 ? "s" : ""} review</strong>,{" "}
        {auto} closed automatically, {done} reviewed.
      </p>
      <label className="run-picker">
        <span>{run.mode === "claude" ? "Triaged by Claude" : "Triaged by rules"}</span>
        <select value={run.run_id} onChange={(e) => onOpenRun(e.target.value)} aria-label="Open a previous run">
          {!inList && <option value={run.run_id}>{when(run.started_at)}</option>}
          {history.items.map((h) => (
            <option key={h.run_id} value={h.run_id}>
              {when(h.started_at)}: {h.needs_review ? `${h.needs_review} to review` : "none to review"}
              {h.reviewed ? `, ${h.reviewed} reviewed` : ""}{h.mode === "claude" ? ", Claude" : ""}
            </option>
          ))}
        </select>
        {history.total > history.items.length && (
          <span className="muted small">latest {history.items.length} of {history.total}</span>
        )}
      </label>
    </section>
  );
}
