// Thin client for the FastAPI backend. All paths are relative, so the Vite
// dev proxy (or FastAPI serving the built app) handles the host.
const BASE = import.meta.env.VITE_API_BASE || "";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not JSON */ }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => request("/api/health"),
  alerts: () => request("/api/alerts"),
  triage: ({ offline = false, alertIds } = {}) =>
    request("/api/triage", { method: "POST", body: JSON.stringify({ offline, alert_ids: alertIds }) }),
  runs: (limit = 20) => request(`/api/runs?limit=${limit}`),
  latestRun: () => request("/api/runs/latest"),
  run: (runId) => request(`/api/runs/${runId}`),
  review: (runId, groupId, body) =>
    request(`/api/runs/${runId}/decisions/${groupId}/review`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
