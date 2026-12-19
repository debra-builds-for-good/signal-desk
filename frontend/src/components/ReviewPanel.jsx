import { useState } from "react";
import { DISPOSITIONS, DISPOSITION_LABEL, SEVERITIES, SEVERITY_LABEL } from "../labels.js";

export default function ReviewPanel({ decision, onReview }) {
  const [mode, setMode] = useState(null); // null | "override"
  const [disposition, setDisposition] = useState(decision.disposition);
  const [severity, setSeverity] = useState(decision.severity);
  const [note, setNote] = useState("");
  const [analyst, setAnalyst] = useState(() => localStorageGet("sd-analyst") || "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const r = decision.review;
  if (r) {
    return (
      <section className="block review-done">
        <h3>Analyst review</h3>
        <p>
          {r.action === "accept" ? "Accepted" : "Overridden"} by {r.analyst}
          {r.action === "override" && (
            <> to <strong>{DISPOSITION_LABEL[r.disposition]}</strong>, {SEVERITY_LABEL[r.severity].toLowerCase()} severity</>
          )}.
        </p>
        {r.note && <blockquote>{r.note}</blockquote>}
      </section>
    );
  }

  const send = async (action) => {
    setSaving(true);
    setError(null);
    localStorageSet("sd-analyst", analyst);
    try {
      await onReview(decision.group_id, {
        action,
        analyst: analyst || "analyst",
        note,
        ...(action === "override" ? { disposition, severity } : {}),
      });
    } catch (e) {
      setError(`Review not saved: ${e.message}`);
      setSaving(false);
    }
  };

  const unchanged = disposition === decision.disposition && severity === decision.severity;

  return (
    <section className="block review">
      <h3>Your review</h3>
      <div className="field-row">
        <label className="field">
          <span>Analyst</span>
          <input value={analyst} onChange={(e) => setAnalyst(e.target.value)} placeholder="Your name" />
        </label>
      </div>

      {mode === "override" && (
        <div className="field-row">
          <label className="field">
            <span>Disposition</span>
            <select value={disposition} onChange={(e) => setDisposition(e.target.value)}>
              {DISPOSITIONS.map((d) => <option key={d} value={d}>{DISPOSITION_LABEL[d]}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Severity</span>
            <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{SEVERITY_LABEL[s]}</option>)}
            </select>
          </label>
        </div>
      )}

      <label className="field">
        <span>Note {mode === "override" ? "(why you changed it)" : "(optional)"}</span>
        <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>

      {error && <p className="field-error" role="alert">{error}</p>}

      <div className="review-actions">
        {mode === "override" ? (
          <>
            <button className="btn-primary" disabled={saving || unchanged} onClick={() => send("override")}>
              Save override
            </button>
            <button className="btn-quiet" disabled={saving} onClick={() => setMode(null)}>Cancel</button>
            {unchanged && <span className="hint">Change the disposition or severity to override</span>}
          </>
        ) : (
          <>
            <button className="btn-primary" disabled={saving} onClick={() => send("accept")}>Accept decision</button>
            <button className="btn-quiet" disabled={saving} onClick={() => setMode("override")}>Override</button>
          </>
        )}
      </div>
    </section>
  );
}

function localStorageGet(k) {
  try { return window.localStorage.getItem(k); } catch { return null; }
}
function localStorageSet(k, v) {
  try { window.localStorage.setItem(k, v); } catch { /* storage unavailable */ }
}
