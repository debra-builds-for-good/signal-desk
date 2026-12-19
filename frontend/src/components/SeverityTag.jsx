import { SEVERITY_LABEL } from "../labels.js";

export default function SeverityTag({ severity, size = "sm" }) {
  return (
    <span className={`sev sev-${severity} sev-${size}`}>{SEVERITY_LABEL[severity] ?? severity}</span>
  );
}
