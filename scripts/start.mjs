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

