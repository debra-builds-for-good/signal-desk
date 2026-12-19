#!/usr/bin/env node
// One command to run Signal Desk locally: `npm start`
//
// First run: creates backend/.venv, installs Python packages, installs the
// frontend's npm packages. Then it starts the FastAPI backend (:8000) and the
// React dev server (:5173) and opens your browser. Ctrl+C stops both.
// The database is migrated and, if empty, seeded on every start (safe to repeat).
//
//   npm start            set up if needed, run both, open browser
//   npm run setup        set up only
//   npm test             run backend and frontend tests
//   npm run db:reset     delete all data and re-seed the bundled data
//   npm start -- --no-open   don't open a browser

import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import net from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const BACKEND = join(ROOT, "backend");
const FRONTEND = join(ROOT, "frontend");
const VENV = join(BACKEND, ".venv");
const WIN = process.platform === "win32";
const VENV_PY = WIN ? join(VENV, "Scripts", "python.exe") : join(VENV, "bin", "python");
const NPM = WIN ? "npm.cmd" : "npm";
const API_PORT = Number(process.env.API_PORT || 8000);
const UI_PORT = Number(process.env.UI_PORT || 5173);
const args = new Set(process.argv.slice(2));

const say = (m) => console.log(`\x1b[1m[signal-desk]\x1b[0m ${m}`);
const fail = (m) => { console.error(`\x1b[31m[signal-desk] ${m}\x1b[0m`); process.exit(1); };

function run(cmd, cmdArgs, opts = {}) {
  const r = spawnSync(cmd, cmdArgs, { stdio: "inherit", shell: WIN, ...opts });
  if (r.status !== 0) fail(`Command failed: ${cmd} ${cmdArgs.join(" ")}`);
}

// ---- Python -----------------------------------------------------------------
function findPython() {
  const candidates = WIN ? [["py", ["-3"]], ["python", []], ["python3", []]] : [["python3", []], ["python", []]];
  for (const [cmd, pre] of candidates) {
    const r = spawnSync(cmd, [...pre, "-c", "import sys;print('%d.%d' % sys.version_info[:2])"], { encoding: "utf8", shell: WIN });
    if (r.status === 0) {
      const [maj, min] = r.stdout.trim().split(".").map(Number);
      if (maj === 3 && min >= 10) return [cmd, pre];
    }
  }
  return null;
}

function setupBackend() {
  if (!existsSync(VENV_PY)) {
    const py = findPython();
    if (!py) fail("Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ and run npm start again.");
    say("Creating Python environment in backend/.venv");
    run(py[0], [...py[1], "-m", "venv", VENV]);
  }
  const req = readFileSync(join(BACKEND, "requirements.txt"));
  const hash = createHash("sha1").update(req).digest("hex");
  const stamp = join(VENV, ".signal-desk-installed");
  if (!existsSync(stamp) || readFileSync(stamp, "utf8") !== hash) {
    say("Installing Python packages (first run only)");
    run(VENV_PY, ["-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", "requirements.txt"], { cwd: BACKEND });
    writeFileSync(stamp, hash);
  }
}

function initDatabase() {
  const where = process.env.DATABASE_URL ? "DATABASE_URL" : "backend/signal_desk.db (SQLite)";
  say(`Preparing database: ${where}`);
  run(VENV_PY, ["-m", "signal_desk.db", args.has("--reset-db") ? "reset" : "init",
    ...(args.has("--reset-db") ? ["--yes"] : [])], { cwd: BACKEND });
}

// ---- Frontend ---------------------------------------------------------------
function setupFrontend() {
  if (!existsSync(join(FRONTEND, "node_modules"))) {
    say("Installing frontend packages (first run only)");
    run(NPM, ["install", "--no-audit", "--no-fund"], { cwd: FRONTEND });
  }
}

// ---- Helpers ----------------------------------------------------------------
function portFree(port) {
  return new Promise((resolve) => {
    const s = net.createServer().once("error", () => resolve(false))
      .once("listening", () => s.close(() => resolve(true))).listen(port, "127.0.0.1");
  });
}

async function waitFor(url, ms = 30000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if ((await fetch(url)).ok) return true; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 400));
  }
  return false;
}

function openBrowser(url) {
  const [cmd, a] = WIN ? ["cmd", ["/c", "start", "", url]]
    : process.platform === "darwin" ? ["open", [url]] : ["xdg-open", [url]];
  spawn(cmd, a, { stdio: "ignore", detached: true }).on("error", () => {}).unref();
}

