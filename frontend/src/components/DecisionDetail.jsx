import SeverityTag from "./SeverityTag.jsx";
import ConfidenceMeter from "./ConfidenceMeter.jsx";
import ToolTrace from "./ToolTrace.jsx";
import ReviewPanel from "./ReviewPanel.jsx";
import { DISPOSITION_LABEL } from "../labels.js";

export default function DecisionDetail({ decision: d, group, trace, threshold, onReview }) {
  if (!d) {
    return (
      <section className="pane pane-detail" aria-label="Decision">
        <div className="empty"><p>Pick a group from the queue to see the agent's reasoning.</p></div>
      </section>
    );
  }

  return (
    <section className="pane pane-detail" aria-labelledby="detail-h">
      <header className={`detail-head band-${d.severity}`}>
        <div className="detail-tags">
          <SeverityTag severity={d.severity} size="lg" />
          <span className="detail-disp">{DISPOSITION_LABEL[d.disposition]}</span>
        </div>
        <h2 id="detail-h">{d.summary}</h2>
        <p className="detail-meta">
          <span className="mono">{d.group_id}</span>, alerts{" "}
          <span className="mono">{d.alert_ids.join(", ")}</span>
          {group?.reason && group.reason !== "Single alert" && <>. {group.reason}</>}
        </p>
      </header>

      <ConfidenceMeter value={d.confidence} threshold={threshold} disposition={d.disposition} />

      {d.guardrail_notes.length > 0 && (
        <section className="block guard">
          <h3>Sent for review by guardrails</h3>
          <ul>{d.guardrail_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </section>
      )}

      <section className="block">
        <h3>Why</h3>
        <ul>{d.rationale.map((r, i) => <li key={i}>{r}</li>)}</ul>
      </section>

      {d.recommended_actions.length > 0 && (
        <section className="block">
          <h3>Recommended next steps</h3>
          <ul className="checks">{d.recommended_actions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          <p className="muted small">The agent can't take these actions. An analyst does.</p>
        </section>
      )}

      <section className="block">
        <h3>Evidence</h3>
        {d.evidence.length ? (
          <ul className="evidence">{d.evidence.map((e, i) => <li key={i} className="mono">{e}</li>)}</ul>
        ) : (
          <p className="muted">No evidence cited.</p>
        )}
      </section>

      <ToolTrace trace={trace} />

      {(d.needs_human_review || d.review) ? (
        <ReviewPanel decision={d} onReview={onReview} />
      ) : (
        <section className="block">
          <h3>Closed automatically</h3>
          <p className="muted">This group passed every guardrail. You can still override it.</p>
          <ReviewPanel decision={d} onReview={onReview} />
        </section>
      )}

      <p className="muted small">Triaged by {d.triaged_by}</p>
    </section>
  );
}
