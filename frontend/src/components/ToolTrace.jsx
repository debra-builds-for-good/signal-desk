import { useState } from "react";
import { TOOL_LABEL } from "../labels.js";

function brief(result) {
  if (result == null) return null;
  if (Array.isArray(result)) return result.length ? `${result.length} past case${result.length > 1 ? "s" : ""}` : "no past cases";
  if (typeof result !== "object") return String(result);
  if ("verdict" in result) return `${result.verdict}${result.score != null ? `, score ${result.score}` : ""}`;
  if ("criticality" in result) return `criticality ${result.criticality}`;
  if ("error" in result) return result.error;
  return Object.entries(result).slice(0, 2).map(([k, v]) => `${k}: ${v}`).join(", ");
}

function tone(result) {
  const v = result?.verdict;
  if (v === "malicious") return "bad";
  if (v === "benign" || v === "allowlisted") return "good";
  return "";
}

export default function ToolTrace({ trace }) {
  const [open, setOpen] = useState(false);
  if (!trace.length) return null;
  return (
    <section className="block">
      <h3>
        <button className="disclose" aria-expanded={open} onClick={() => setOpen(!open)}>
          What the agent looked up <span className="count">{trace.length}</span>
        </button>
      </h3>
      {open && (
        <ol className="trace">
          {trace.map((t, i) => (
            <li key={i}>
              <span className="trace-tool">{TOOL_LABEL[t.tool] ?? t.tool}</span>
              <code>{Object.values(t.input ?? {}).filter(Boolean).join(", ")}</code>
              {brief(t.result) && <span className={`trace-res ${tone(t.result)}`}>{brief(t.result)}</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
