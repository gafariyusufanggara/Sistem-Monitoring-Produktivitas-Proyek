#!/usr/bin/env node
/**
 * qa-api.mjs — one command = the mechanical backend gate (G3 + G6b-for-API).
 *
 * Frontend gates (qa-gate, qa-perf) cannot see a server. This runs the backend's
 * own tests + coverage, boots the REAL HTTP server on an ephemeral port and hits
 * a declared smoke contract, and scans source for hardcoded secrets. It turns
 * "the API works" into an exit code instead of an assertion.
 *
 * It is project-agnostic and polyglot: point --dir at a backend that has a
 * qa-api.config.json declaring how to start it, how to run tests/coverage and
 * what to smoke (format: .opencode/sops/stacks/_backend.md). The config's
 * `framework` (node|python|go|rust) selects default commands and output parsers.
 * Rust requires an explicit coverage command in the config.
 *
 * Honesty: a missing test runner, a server that never becomes ready, or a smoke
 * check that cannot run is INCOMPLETE (exit 3) — never a silent PASS. If the
 * runner's pass count cannot be read, that is INCOMPLETE too, not "0 failed".
 *
 * Usage: node .opencode/scripts/qa-api.mjs [--dir server]
 *        [--python <path-to-python>]   (override the interpreter; default: python)
 * Exit: 0 pass · 1 a check failed · 2 cannot run · 3 measurement incomplete.
 */
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, readdirSync, renameSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve, relative } from "node:path";
import { tmpdir } from "node:os";
import { hashWithExts } from "./lib-gate-hash.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");
const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] ? argv[i + 1] : d; };
const targetDir = resolve(root, opt("--dir", "server"));
const statusKey = encodeURIComponent((relative(root, targetDir) || "root").replace(/\\/g, "/"));
const statusPath = join(root, ".opencode", "api-status", `${statusKey}.json`);
const cfgPath = join(targetDir, "qa-api.config.json");
function statusUnavailable() {
  console.error("qa-api: INCOMPLETE — could not persist backend status evidence. Not a pass.");
  process.exit(3);
}

function writeStatus(report) {
  let tempDir;
  try {
    const dir = dirname(statusPath);
    mkdirSync(dir, { recursive: true });
    tempDir = mkdtempSync(join(dir, ".qa-api-"));
    const tempPath = join(tempDir, "status.json");
    writeFileSync(tempPath, JSON.stringify(report, null, 2) + "\n");
    renameSync(tempPath, statusPath);
    return true;
  } catch {
    return false;
  } finally {
    if (tempDir) { try { rmSync(tempDir, { recursive: true, force: true }); } catch { /* temp cleanup only */ } }
  }
}

// A failed, interrupted or unrecordable run must not leave the previous PASS.
try { rmSync(statusPath, { force: true }); } catch { statusUnavailable(); }
function stop(reason, code = 3) {
  console.error(`qa-api: ${code === 3 ? "INCOMPLETE" : "INVALID CONFIG"} — ${reason}. Not a pass.`);
  if (!writeStatus({ tool: "qa-api", ok: false, incomplete: true, reason, at: new Date().toISOString(), dir: targetDir })) {
    statusUnavailable();
  }
  process.exit(code);
}

// Diagnostics must not quote config values, request paths, or child output:
// credentials can occur in any of them, including malformed JSON or boot logs.
const invalid = (reason) => stop(reason, 2);
const isRecord = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const isCommand = (value) => Array.isArray(value) && value.length > 0 &&
  value.every((arg) => typeof arg === "string" && !arg.includes("\0")) && value[0].trim().length > 0;
const isLocalPath = (value) => typeof value === "string" && /^\/(?!\/)/.test(value) && !/[\\#\s\x00-\x1f\x7f]/.test(value);
const isPercent = (value) => Number.isFinite(value) && value >= 0 && value <= 100;

if (argv.some((arg) => arg === "--coverage-min" || arg.startsWith("--coverage-min="))) {
  invalid("set coverageMin in qa-api.config.json instead of using --coverage-min");
}

// Keep this extension set in sync with precommit-gate.mjs.
const BACKEND_EXT = new Set([".mjs", ".js", ".cjs", ".ts", ".sql", ".json", ".py", ".go", ".rs"]);
function sourceSnapshot() {
  try { return hashWithExts([targetDir], root, BACKEND_EXT, { strict: true }); }
  catch { stop("backend source snapshot could not read its inputs"); }
}
const before = sourceSnapshot();
let cfg;
try { cfg = JSON.parse(readFileSync(cfgPath, "utf8")); } catch (e) {
  invalid(e.code === "ENOENT" ? "qa-api.config.json is missing" : "qa-api.config.json could not be read as JSON");
}
if (!isRecord(cfg)) invalid("qa-api.config.json must contain an object");
if (cfg.framework !== undefined && typeof cfg.framework !== "string") invalid("framework must be node, python, go, or rust");
for (const name of ["test", "coverage", "start"]) {
  if (cfg[name] !== undefined && !isCommand(cfg[name])) invalid(`${name} must be a nonempty command array of strings`);
}
if (cfg.python !== undefined && (typeof cfg.python !== "string" || !cfg.python.trim() || cfg.python.includes("\0"))) {
  invalid("python must be a nonempty executable path");
}
if (cfg.env !== undefined && !isRecord(cfg.env)) invalid("env must be an object");
if (cfg.secretScanAllow !== undefined && (!Array.isArray(cfg.secretScanAllow) ||
    cfg.secretScanAllow.some((item) => typeof item !== "string" || !item.trim()))) {
  invalid("secretScanAllow must be an array of nonempty file suffixes");
}
if (cfg.readyPath !== undefined && !isLocalPath(cfg.readyPath)) invalid("readyPath must be a local URL path");
if (cfg.hasAuth !== undefined && typeof cfg.hasAuth !== "boolean") invalid("hasAuth must be a boolean when set");
if (!Array.isArray(cfg.smoke) || cfg.smoke.length === 0) invalid("smoke must be a nonempty array");
const expected = new Set();
const smokeCases = cfg.smoke.map((entry, index) => {
  const field = `smoke[${index}]`;
  if (!isRecord(entry)) invalid(`${field} must be an object`);
  if (!isLocalPath(entry.path)) invalid(`${field}.path must be a local URL path`);
  const method = entry.method === undefined ? "GET" : entry.method;
  if (typeof method !== "string" || !/^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/.test(method) || /^(CONNECT|TRACE|TRACK)$/i.test(method)) {
    invalid(`${field}.method must be a supported HTTP method`);
  }
  if (entry.body !== undefined && /^(GET|HEAD)$/i.test(method)) invalid(`${field}.body is not allowed for GET or HEAD`);
  if (!Number.isInteger(entry.expect) || entry.expect < 200 || entry.expect > 599) {
    invalid(`${field}.expect must be an integer HTTP status from 200 to 599`);
  }
  expected.add(entry.expect);
  return { ...entry, method };
});
const required = cfg.hasAuth === true ? [200, 400, 404, 401] : [200, 400, 404];
const missing = required.filter((code) => !expected.has(code));
if (missing.length) invalid(`smoke is missing expected status(es): ${missing.join(", ")}`);
const COV_MIN = cfg.coverageMin ?? 70;
if (!isPercent(COV_MIN)) invalid("coverageMin must be a number from 0 to 100");
const FRAMEWORK = (cfg.framework || "node").toLowerCase();
const nodeExe = process.execPath;
const PYTHON_BIN = opt("--python", cfg.python || (process.platform === "win32" ? "python" : "python3"));

// Map a config command array to the real executable for this machine.
const cmdOf = (arr) => {
  if (!arr || !arr.length) return arr;
  const head = arr[0];
  if (head === "node") return [nodeExe, ...arr.slice(1)];
  // A python command: honour the configured/overridden interpreter.
  if (head === "python" || head === "python3" || head === "py") return [PYTHON_BIN, ...arr.slice(1)];
  // On Windows, bare package-manager names need their .cmd shim when not run via a shell.
  if (process.platform === "win32" && ["npm", "npx", "pnpm", "yarn"].includes(head)) return [head + ".cmd", ...arr.slice(1)];
  return arr;
};

// Default commands per framework (only used when the config omits them). No
// extra -q: a project-level `addopts = "-q"` plus our -q would become -qq and
// hide the "N passed" summary the parser needs.
const DEFAULT_TEST = {
  python: ["python", "-m", "pytest"],
  node: ["node", "--test"],
  go: ["go", "test", "./..."],
  rust: ["cargo", "test"],
}[FRAMEWORK];
const DEFAULT_COVERAGE = {
  python: ["python", "-m", "pytest", "--cov=.", "--cov-report=term"],
  node: ["node", "--test", "--experimental-test-coverage"],
  go: ["go", "test", "-cover", "./..."],
  rust: null,
}[FRAMEWORK];
if (!Array.isArray(DEFAULT_TEST)) invalid("framework must be node, python, go, or rust");
if (!cfg.start) stop("config has no 'start' command");
const covCmd = cfg.coverage || DEFAULT_COVERAGE;
if (!covCmd) stop("config has no 'coverage' command for Rust");

// Both phases have the same working directory and environment. Reuse an exact
// resolved invocation only within this gate run, never across source changes.
const invocations = new Map();
function runCmd(arr) {
  const resolved = cmdOf(arr);
  const key = JSON.stringify(resolved);
  if (!invocations.has(key)) {
    invocations.set(key, new Promise((res) => {
      const [cmd, ...args] = resolved;
      try {
        const p = spawn(cmd, args, { cwd: targetDir, shell: false, stdio: ["ignore", "pipe", "ignore"] });
        let out = "";
        p.stdout.setEncoding("utf8");
        p.stdout.on("data", (d) => (out += d));
        p.once("close", (code) => res({ code, out }));
        p.once("error", () => res({ code: null, out: "" }));
      } catch {
        res({ code: null, out: "" });
      }
    }));
  }
  return invocations.get(key);
}

// Do not rerun an actual failure or add pytest flags to an arbitrary wrapper.
function canRetryPytest(cmd, run) {
  return FRAMEWORK === "python" && run.code === 0 && !parseCounts(run.out).fail &&
    ((cmd[1] === "-m" && cmd[2] === "pytest") || /(?:^|[\\/])pytest(?:\.exe)?$/i.test(cmd[0])) &&
    !cmd.some((arg) => arg === "-o" || arg.startsWith("-oaddopts=") || arg.startsWith("--override-ini"));
}

// Parse "N passed" and "M failed" from the common runners:
//   node --test : "# pass 12" / "# fail 0"
//   pytest      : "12 passed, 1 failed in 0.5s"  (pytest -q also prints this)
//   vitest/jest : "Tests  12 passed" / "Tests: 1 failed, 12 passed"
function parseCounts(text) {
  const t = text || "";
  let pass = null, fail = null;
  let m = /(?:#|\u2139)\s*pass (\d+)/.exec(t); if (m) pass = Number(m[1]);
  m = /(?:#|\u2139)\s*fail (\d+)/.exec(t); if (m) fail = Number(m[1]);
  if (pass === null) { m = /\b(\d+)\s+passed\b/.exec(t); if (m) pass = Number(m[1]); }
  if (fail === null) { m = /\b(\d+)\s+failed\b/.exec(t); if (m) fail = Number(m[1]); }
  if (pass === null && FRAMEWORK === "go") {
    const ok = (t.match(/^ok\s+/gm) || []).length;
    const bad = (t.match(/^FAIL(?:\s|$)/gm) || []).length;
    if (ok + bad > 0) { pass = ok; fail = bad; }
  }
  return { pass, fail };
}

function readPercent(cell, requireSymbol = true) {
  const match = /^(\d+(?:\.\d+)?)(%)?$/.exec(cell ?? "");
  const value = Number(match?.[1]);
  return isPercent(value) && (!requireSymbol || match[2]) ? value : null;
}

function parseCoverage(text) {
  let pipeColumns = null;
  let llvmColumns = null;
  let lineCoverage = null;
  const goStatements = [];
  // Strip reporter colors and the prefixes used by Node's TAP/spec reporters.
  for (const raw of text.replace(/\x1b\[[0-9;]*m/g, "").split(/\r?\n/)) {
    const row = raw.trim().replace(/^(?:#|\u2139)\s*/, "");
    let value = null;
    if (row.includes("|")) {
      const cells = row.split("|").map((cell) => cell.trim());
      if (/^files?$/i.test(cells[0])) pipeColumns = cells;
      if (/^all files$/i.test(cells[0]) && pipeColumns) {
        const lineIndex = pipeColumns.findIndex((column) => /^(?:%\s*lines?|lines?\s*%)$/i.test(column));
        value = readPercent(cells[lineIndex], false);
        pipeColumns = null;
      }
    } else if (FRAMEWORK === "rust") {
      const cells = row.split(/\s{2,}/);
      if (cells[0] === "Filename") llvmColumns = cells;
      if (cells[0] === "TOTAL" && llvmColumns) {
        const lineIndex = llvmColumns.indexOf("Lines");
        if (lineIndex >= 0 && llvmColumns[lineIndex + 1] === "Missed Lines" && llvmColumns[lineIndex + 2] === "Cover") {
          value = readPercent(cells[lineIndex + 2]);
        }
        llvmColumns = null;
      }
    } else if (FRAMEWORK === "python") {
      // A branch-enabled pytest-cov TOTAL includes extra counters and its
      // aggregated Cover percentage is not a line-only measurement.
      const total = /^TOTAL\s+\d+\s+\d+\s+(\d+(?:\.\d+)?%)(?:\s|$)/.exec(row);
      if (total) value = readPercent(total[1]);
    } else if (FRAMEWORK === "node") {
      const summary = /^Lines\s*:\s*(\d+(?:\.\d+)?%)(?:\s|$)/i.exec(row);
      if (summary) value = readPercent(summary[1]);
    }
    if (FRAMEWORK === "go") {
      const coverage = /(?:^|\s)coverage:\s*(\d+(?:\.\d+)?%) of statements\s*$/.exec(row);
      const statements = readPercent(coverage?.[1]);
      if (statements !== null) goStatements.push(statements);
    }
    if (value !== null) lineCoverage = lineCoverage === null ? value : Math.min(lineCoverage, value);
  }
  if (lineCoverage !== null) return { percent: lineCoverage, metric: "line" };
  if (goStatements.length) return { percent: Math.min(...goStatements), metric: "statement" };
  return null;
}

function freePort() {
  return new Promise((res, rej) => {
    const s = createServer();
    s.once("error", rej);
    s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
  });
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Only hand the server a throwaway DB when the config actually uses ${DB_PATH};
// otherwise DB_PATH is meaningless (a Node/sqlite app may honour it, a Python
// app with its own data dir does not, and a stray env var can surprise it).
function smokeEnv(port, tmpDb) {
  const base = { PORT: String(port), ...(cfg.env || {}) };
  const usesDbPath = JSON.stringify(cfg.env || {}).includes("${DB_PATH}") || (cfg.start || []).some((s) => String(s).includes("${DB_PATH}"));
  if (usesDbPath) base.DB_PATH = tmpDb;
  return base;
}

async function httpSmoke() {
  const port = await freePort().catch(() => null);
  if (port === null) return { incomplete: "could not reserve a loopback port" };
  const tmpDb = join(tmpdir(), `qa-api-${port}-${Date.now()}.db`);
  const env = smokeEnv(port, tmpDb);
  const [cmd, ...args] = cmdOf(cfg.start.map((s) => s.replace(/\$\{PORT\}/g, String(port)).replace(/\$\{DB_PATH\}/g, tmpDb)));
  let child;
  try {
    child = spawn(cmd, args, { cwd: targetDir, env: { ...process.env, ...env }, shell: false, stdio: "ignore" });
  } catch {
    return { incomplete: "server start command could not run" };
  }
  let stopped = false;
  child.once("error", () => { stopped = true; });
  child.once("exit", () => { stopped = true; });
  const baseUrl = `http://127.0.0.1:${port}`;
  const request = async (path, init, timeout) => {
    const response = await fetch(baseUrl + path, { ...init, redirect: "manual", signal: AbortSignal.timeout(timeout) });
    await response.body?.cancel();
    return response.status;
  };
  try {
    let ready = false;
    const deadline = Date.now() + 10_000;
    while (!stopped && Date.now() < deadline) {
      try {
        if (await request(cfg.readyPath || "/", {}, Math.min(1_000, deadline - Date.now() || 1)) < 500) { ready = true; break; }
      } catch { /* not up yet */ }
      await sleep(200);
    }
    if (stopped) return { incomplete: "server start command exited before smoke" };
    if (!ready) return { incomplete: "server did not become ready in 10s" };
    const results = [];
    for (const [index, s] of smokeCases.entries()) {
      const init = { method: s.method };
      if (s.body !== undefined) { init.headers = { "content-type": "application/json" }; init.body = JSON.stringify(s.body); }
      let status;
      try { status = await request(s.path, init, 5_000); } catch { return { incomplete: `smoke[${index}] could not complete its HTTP request` }; }
      results.push({ index, expect: s.expect, got: status, pass: status === s.expect });
    }
    return { results };
  } finally {
    child.kill();
    await sleep(150);
    try { rmSync(tmpDb, { force: true }); } catch { /* best effort on Windows file lock */ }
  }
}

function secretScan() {
  const findings = [];
  const re = /(password|secret|token|api[_-]?key)\s*[:=]\s*["'][^"']{6,}["']/i;
  const allow = cfg.secretScanAllow || [];
  const SKIP = new Set(["node_modules", "data", "test", "tests", "__tests__", "venv", ".venv", "__pycache__", "build", "dist"]);
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const { name } = entry;
      const p = join(dir, name);
      if (entry.isDirectory()) { if (!SKIP.has(name)) walk(p); continue; }
      // Do not follow links outside the scanned tree or recurse into link cycles.
      if (!entry.isFile() || !/\.(mjs|js|ts|cjs|py|go|rs)$/i.test(name)) continue;
      // Test files hold fixtures, not real secrets; the gate is about shipped code.
      if (/\.(test|spec)\./.test(name) || /^test_.*\.py$/.test(name)) continue;
      const rel = relative(targetDir, p).replace(/\\/g, "/");
      if (allow.some((a) => rel.endsWith(a))) continue;
      const lines = readFileSync(p, "utf8").split("\n");
      lines.forEach((ln, i) => {
        if (!re.test(ln)) return;
        const location = rel.replace(/[\x00-\x1f\x7f]/g, "?");
        findings.push(`${location}:${i + 1}: [redacted]`);
      });
    }
  };
  try { walk(targetDir); } catch { stop("secret scan could not read the backend source tree"); }
  return findings;
}

// --- run -------------------------------------------------------------------
const checks = [];
const push = (name, pass, detail) => checks.push({ name, pass, detail });

console.log(`qa-api: ${targetDir}  (framework=${FRAMEWORK}, coverage>=${COV_MIN}%)`);

// 1) tests. The built-in coverage commands run the same default suite, even
// when spelled out in config. Preserve distinct custom commands.
let testCmd = cfg.test || DEFAULT_TEST;
const sameCommand = (left, right) => JSON.stringify(cmdOf(left)) === JSON.stringify(cmdOf(right));
if (DEFAULT_COVERAGE && sameCommand(testCmd, DEFAULT_TEST) && sameCommand(covCmd, DEFAULT_COVERAGE)) testCmd = covCmd;
let tr = await runCmd(testCmd);
let tc = parseCounts(tr.out);
// Neutralize quiet pytest addopts only when a successful invocation hides a
// summary. A failing coverage/test command must not be rescued by a retry.
if (tc.pass === null && canRetryPytest(testCmd, tr)) {
  tr = await runCmd([...testCmd, "-o", "addopts="]);
  tc = parseCounts(tr.out);
}
if (tr.code === null) stop("test command could not complete");
if (tc.pass === null && tr.code === 0) stop("test pass-count unreadable; the test runner must report its passed count");
const tPass = tc.pass;
const tFail = tc.fail ?? 0;
const exitDetail = (code) => code === null ? "command did not complete" : `command exited ${code}`;
push("tests", tr.code === 0 && tFail === 0 && tPass > 0,
  tr.code !== 0 ? exitDetail(tr.code) : `${tPass} passed, ${tFail} failed`);

// 2) coverage. Keep the report from the same invocation if a shared runner
// needed its quiet-mode fallback to produce usable test evidence.
let cr = sameCommand(testCmd, covCmd) ? tr : await runCmd(covCmd);
let cov = parseCoverage(cr.out);
if (cov === null && canRetryPytest(covCmd, cr)) {
  cr = await runCmd([...covCmd, "-o", "addopts="]);
  cov = parseCoverage(cr.out);
}
const coverageDetail = cov === null ? "coverage not reported" : `${cov.percent}% ${cov.metric}`;
push("coverage", cr.code === 0 && cov !== null && cov.percent >= COV_MIN,
  cr.code !== 0 ? exitDetail(cr.code) : cov === null ? coverageDetail : `${coverageDetail} (min ${COV_MIN}%)`);

// 3) http smoke (real server over a real socket)
const smoke = await httpSmoke();
if (smoke.incomplete) stop(smoke.incomplete);
const smokeFails = smoke.results.filter((r) => !r.pass);
push("http smoke", smokeFails.length === 0, `${smoke.results.length - smokeFails.length}/${smoke.results.length} endpoints as expected`);

// 4) secret scan
const secrets = secretScan();
push("no hardcoded secrets", secrets.length === 0, secrets.length ? `${secrets.length} finding(s)` : "none");

// --- report ----------------------------------------------------------------
const ok = checks.every((c) => c.pass);
// Do not stamp new source with old evidence if a step changed the inputs.
const { hash: srcHash, files: srcFiles } = sourceSnapshot();
if (srcHash !== before.hash || srcFiles !== before.files) stop("backend inputs changed during verification; rerun qa-api");
if (!writeStatus({
  tool: "qa-api", v: 2, at: new Date().toISOString(), dir: targetDir, framework: FRAMEWORK, ok,
  srcHash, srcFiles,
  tests: { pass: tPass, fail: tFail }, coverage: cov?.percent ?? null, coverageMetric: cov?.metric ?? null, coverageMin: COV_MIN,
  smoke: smoke.results, secretFindings: secrets, checks,
})) statusUnavailable();

console.log("");
for (const c of checks) console.log(`  ${c.pass ? "PASS" : "FAIL"}  ${c.name}: ${c.detail}`);
for (const s of smoke.results) if (!s.pass) console.log(`        smoke[${s.index}]: got ${s.got}, expected ${s.expect}`);
for (const s of secrets) console.log(`        secret? ${s}`);
console.log("");
if (ok) { console.log(`qa-api: PASS  (${tPass} tests, ${coverageDetail} coverage, ${smoke.results.length} smoke checks)  -> ${statusPath}`); process.exit(0); }
console.log(`qa-api: FAIL  (${checks.filter((c) => !c.pass).map((c) => c.name).join(", ")})  -> ${statusPath}`);
process.exit(1);
