import SeverityTag from "./SeverityTag.jsx";
import { time } from "../labels.js";

export default function AlertList({ alerts, highlight, onPick }) {
  return (
    <section className="pane pane-alerts" aria-labelledby="alerts-h">
      <h2 id="alerts-h">Incoming alerts <span className="count">{alerts.length}</span></h2>
      <ul className="alert-list">
        {alerts.map((a) => (
          <li key={a.id}>
            <button
              className={`alert ${highlight.has(a.id) ? "is-linked" : ""}`}
              onClick={() => onPick(a.id)}
              aria-pressed={highlight.has(a.id)}
            >
              <span className="alert-top">
                <span className="mono">{a.id}</span>
                <SeverityTag severity={a.vendor_severity} />
              </span>
              <span className="alert-rule">{a.rule}</span>
              <span className="alert-meta">
                {a.source}, <span className="mono">{a.host || a.user}</span>, {time(a.timestamp)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
