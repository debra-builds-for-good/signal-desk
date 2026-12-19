import { pct } from "../labels.js";

// Shows the agent's confidence against the auto-close guardrail line.
const CLOSING = ["false_positive", "benign_true_positive"];

export default function ConfidenceMeter({ value, threshold = 0.85, disposition }) {
  const above = value >= threshold;
  const closing = !disposition || CLOSING.includes(disposition);
  const explain = !closing
    ? `confident. The line marks the ${pct(threshold)} needed to close an alert. Escalations and investigations always go to an analyst.`
    : above
      ? `confident. Closing needs ${pct(threshold)} or more, so this one clears the line.`
      : `confident. Closing needs ${pct(threshold)} or more, so an analyst checks it.`;
  return (
    <figure className="meter">
      <div
        className="meter-track"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(value * 100)}
        aria-label="Agent confidence"
      >
        <div className={`meter-fill ${above ? "is-above" : ""}`} style={{ width: pct(value) }} />
        <div className="meter-line" style={{ left: pct(threshold) }} />
      </div>
      <figcaption>
        <span className="meter-value">{pct(value)}</span>
        <span>{explain}</span>
      </figcaption>
    </figure>
  );
}
