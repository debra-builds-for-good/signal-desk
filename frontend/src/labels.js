export const SEVERITIES = ["info", "low", "medium", "high", "critical"];

export const SEVERITY_LABEL = {
  info: "Info", low: "Low", medium: "Medium", high: "High", critical: "Critical",
};

export const DISPOSITIONS = ["escalate", "investigate", "benign_true_positive", "false_positive"];

export const DISPOSITION_LABEL = {
  escalate: "Escalate",
  investigate: "Investigate",
  benign_true_positive: "Benign, expected",
  false_positive: "False positive",
};

export const TOOL_LABEL = {
  check_reputation: "Checked reputation",
  lookup_asset: "Looked up asset",
  lookup_user: "Looked up user",
  get_disposition_history: "Checked past cases",
  submit_triage: "Submitted decision",
};

// Matches guardrail 3 in backend/signal_desk/guardrails.py
export const AUTO_CLOSE_THRESHOLD = 0.85;

export const pct = (x) => `${Math.round(x * 100)}%`;

export const time = (iso) =>
  new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
