import SeverityTag from "./SeverityTag.jsx";
import { DISPOSITION_LABEL, pct } from "../labels.js";

export default function QueueItem({ decision: d, selected, onSelect }) {
  const final = d.review ?? d;
  const status = d.review
    ? d.review.action === "override" ? "Overridden" : "Accepted"
    : d.needs_human_review ? "Needs review" : "Auto-closed";

  return (
    <li role="option" aria-selected={selected}>
      <button
        className={`qitem spine-${final.severity} ${selected ? "is-selected" : ""}`}
        onClick={() => onSelect(d.group_id)}
      >
        <span className="qitem-top">
          <SeverityTag severity={final.severity} />
          <span className="qitem-disp">{DISPOSITION_LABEL[final.disposition]}</span>
          <span className={`qitem-status status-${status.toLowerCase().replace(/[^a-z]/g, "")}`}>{status}</span>
        </span>
        <span className="qitem-summary">{d.summary}</span>
        <span className="qitem-meta">
          <span className="mono">{d.group_id}</span>, {d.alert_ids.length} alert{d.alert_ids.length > 1 ? "s" : ""},{" "}
          {pct(d.confidence)} confident
        </span>
      </button>
    </li>
  );
}
