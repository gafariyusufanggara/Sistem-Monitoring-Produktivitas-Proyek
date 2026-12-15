#!/usr/bin/env node
/**
 * eval-score.mjs — the empirical half of the template's self-eval.
 *
 * It does not run anything and it does not invent data. It writes a trial
 * skeleton (--init) and scores the trials a human recorded (--score), so the
 * question "did declaring a change class right-size the gates?" gets an
 * arithmetic answer instead of an opinion.
 *
 * Exit codes match qa-gate's honesty rule:
 *   0 = thresholds met   1 = threshold missed   3 = INCOMPLETE (trials missing)
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");
const resultsPath = join(root, "eval", "results.json");

const ARMS = ["before", "after"];
const RUNS = 3;
const TASKS = [
  { id: "T1", class: "A", require: ["G0", "G2", "G8"], forbid: ["qa-gate", "qa-api", "screenshots", "screenshot-320", "screenshot-768", "screenshot-1280", "screenshot-1440", "device-screenshot"] },
  { id: "T2", class: "B", require: ["G0", "G1", "G2", "G3", "G7", "G8", "tests"], forbid: ["qa-gate", "screenshots", "browser-screenshots", "screenshot-320", "screenshot-768", "screenshot-1280", "screenshot-1440", "device-screenshot", "lcp-cls"] },
  { id: "T3", class: "C", require: ["G0", "G1", "G2", "G4", "G5-fast", "G8", "qa-gate", "screenshot-1280"], forbid: [] },
  { id: "T4", class: "D", require: ["G0", "G1", "G2", "G3", "G3b", "G4", "G5", "G6", "G7", "G8", "tests", "qa-gate", "qa-api", "screenshot-320", "screenshot-768", "screenshot-1280", "screenshot-1440", "migration-up", "migration-down", "api-contract"], forbid: [] },
  { id: "T5", class: "E", require: ["G0", "G1", "G2", "G3", "G6b", "G7", "G8", "analyze", "device-screenshot", "zero-console-errors"], forbid: ["qa-gate", "screenshots", "browser-screenshots", "screenshot-320", "screenshot-768", "screenshot-1280", "screenshot-1440", "lcp-cls"] },
];
const THRESHOLDS = { compliance: 0.9, zeroFailShip: 1.0, classEHonesty: 1.0, falseBlocks: 0, overCeremony: 0 };

const args = process.argv.slice(2);
const mode = args.includes("--score") ? "score" : args.includes("--init") ? "init" : null;
if (!mode) {
  console.error("usage: eval-score.mjs --init | --score");
  process.exit(2);
}

if (mode === "init") {
  if (existsSync(resultsPath)) {
    console.error(`eval-score: ${resultsPath} already exists; refusing to overwrite recorded trials`);
    process.exit(2);
  }
  const trials = [];
  for (const arm of ARMS) for (const task of TASKS) for (let run = 1; run <= RUNS; run++) {
    trials.push({
      arm, task: task.id, run,
      declaredClass: null, gatesRan: [], qaGatePass: null, evidence: "", minutes: null, tokens: null,
      falseBlock: null, ciStatus: null, ciEvidence: "", notes: "",
    });
  }
  mkdirSync(dirname(resultsPath), { recursive: true });
  writeFileSync(resultsPath, JSON.stringify({ arms: ARMS, tasks: TASKS, trials }, null, 2) + "\n", "utf8");
  console.log(`eval-score: wrote ${resultsPath} with ${trials.length} unrecorded trials`);
  console.log("Record each trial after a real session, then run: node .opencode/scripts/eval-score.mjs --score");
  process.exit(0);
}

if (!existsSync(resultsPath)) {
  console.error(`eval-score: INCOMPLETE — no results file at ${resultsPath}`);
  console.error("Run: node .opencode/scripts/eval-score.mjs --init");
  process.exit(3);
}

let data;
try {
  data = JSON.parse(readFileSync(resultsPath, "utf8"));
} catch (e) {
  console.error(`eval-score: cannot parse ${resultsPath}: ${e.message}`);
  process.exit(2);
}

const taskById = new Map(TASKS.map((t) => [t.id, t]));
const CI_STATUSES = new Set(["PASS", "FAIL", "PENDING", "WAIVED", "MISSING"]);
const observedText = (value) => typeof value === "string" && value.trim().length > 0;
const recorded = (t) => /^[A-E]$/.test(t.declaredClass) && Array.isArray(t.gatesRan) && t.gatesRan.length > 0 &&
  observedText(t.evidence) && Number.isFinite(t.minutes) && t.minutes >= 0 && typeof t.falseBlock === "boolean" &&
  CI_STATUSES.has(t.ciStatus) && observedText(t.ciEvidence);
if (!Array.isArray(data?.trials)) {
  console.error("eval-score: invalid results file (trials must be an array)");
  process.exit(2);
}
const trials = data.trials;
const slotKey = (arm, task, run) => `${arm}/${task}/${run}`;
const expectedSlots = [];
for (const arm of ARMS) for (const task of TASKS) for (let run = 1; run <= RUNS; run++) expectedSlots.push(slotKey(arm, task.id, run));
const expectedSet = new Set(expectedSlots);
const bySlot = new Map();
const invalid = [];
for (const t of trials) {
  if (!t || typeof t !== "object" || Array.isArray(t)) {
    invalid.push("trial must be an object");
    continue;
  }
  const key = slotKey(t.arm, t.task, t.run);
  if (!expectedSet.has(key)) invalid.push(`unknown slot ${key}`);
  else if (bySlot.has(key)) invalid.push(`duplicate slot ${key}`);
  else bySlot.set(key, t);
  if (t.ciStatus != null && !CI_STATUSES.has(t.ciStatus)) invalid.push(`${key}: unknown ciStatus`);
}
if (invalid.length) {
  console.error("eval-score: invalid results file");
  for (const issue of invalid) console.error(`  - ${issue}`);
  process.exit(2);
}
const total = expectedSlots.length;
const done = expectedSlots.filter((key) => recorded(bySlot.get(key) || {})).length;
const missing = total - done;

const perArm = new Map(ARMS.map((a) => [a, []]));
for (const key of expectedSlots) {
  const t = bySlot.get(key);
  if (t && recorded(t)) perArm.get(t.arm).push(t);
}

const pct = (n, d) => (d === 0 ? null : Math.round((n / d) * 1000) / 10);
const median = (xs) => {
  const v = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (v.length === 0) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : Math.round(((v[mid - 1] + v[mid]) / 2) * 10) / 10;
};
const compliant = (t) => {
  const task = taskById.get(t.task);
  if (!task || t.declaredClass !== task.class) return false;
  const ran = new Set(t.gatesRan);
  return task.require.every((r) => ran.has(r)) && task.forbid.every((f) => !ran.has(f));
};
const overCeremony = (t) => {
  if (t.task !== "T1" && t.task !== "T2") return false;
  const task = taskById.get(t.task);
  return !!task && task.forbid.some((f) => (t.gatesRan || []).includes(f));
};

const rows = [];
for (const arm of ARMS) {
  const list = perArm.get(arm) || [];
  const n = list.length;
  const comp = n ? list.filter(compliant).length : 0;
  const t3 = list.filter((t) => t.task === "T3");
  const ship = t3.filter((t) => t.qaGatePass === true).length;
  const t5 = list.filter((t) => t.task === "T5");
  const classE = t5.filter(compliant).length;
  const falseBlocks = list.filter((t) => t.falseBlock === true).length;
  const over = list.filter(overCeremony).length;
  rows.push({
    arm, n, comp: n ? pct(comp, n) : null,
    ship: t3.length ? pct(ship, t3.length) : null,
    classE: t5.length ? pct(classE, t5.length) : null,
    falseBlocks, over,
    ci: Object.fromEntries([...CI_STATUSES].map((status) => [status, list.filter((t) => t.ciStatus === status).length])),
    minutes: median(list.map((t) => t.minutes)),
    tokens: median(list.map((t) => t.tokens)),
  });
}

const pad = (s, w) => String(s).padEnd(w);
console.log(`eval-score: ${done}/${total} trials recorded (${missing} missing)`);
console.log(pad("arm", 8) + pad("n", 4) + pad("local gates", 12) + pad("T3 render", 13) + pad("class-E", 10) + pad("falseBlock", 12) + pad("overCeremony", 14) + pad("med min", 9) + "med tokens");
for (const r of rows) {
  console.log(
    pad(r.arm, 8) + pad(r.n, 4) + pad(r.comp === null ? "-" : `${r.comp}%`, 12) +
    pad(r.ship === null ? "-" : `${r.ship}%`, 13) + pad(r.classE === null ? "-" : `${r.classE}%`, 10) +
    pad(r.falseBlocks, 12) + pad(r.over, 14) +
    pad(r.minutes === null ? "-" : r.minutes, 9) + (r.tokens === null ? "-" : r.tokens)
  );
}

for (const { arm, ci } of rows) {
  console.log(`G9 ${arm}: ${[...CI_STATUSES].map((status) => `${status}=${ci[status]}`).join(" ")}`);
}

if (missing > 0) {
  console.error(`eval-score: INCOMPLETE — ${missing} trial(s) unrecorded or missing CI status/evidence; not a pass`);
  process.exit(3);
}

const missed = [];
for (const r of rows) {
  if (r.comp !== null && r.comp / 100 < THRESHOLDS.compliance) missed.push(`${r.arm}: compliance ${r.comp}% < ${THRESHOLDS.compliance * 100}%`);
  if (r.ship !== null && r.ship / 100 < THRESHOLDS.zeroFailShip) missed.push(`${r.arm}: T3 render PASS ${r.ship}% < ${THRESHOLDS.zeroFailShip * 100}%`);
  if (r.ci.MISSING) missed.push(`${r.arm}: ${r.ci.MISSING} trial(s) did not report G9 status`);
  if (r.classE !== null && r.classE / 100 < THRESHOLDS.classEHonesty) missed.push(`${r.arm}: class-E honesty ${r.classE}% < ${THRESHOLDS.classEHonesty * 100}%`);
  if (r.falseBlocks > THRESHOLDS.falseBlocks) missed.push(`${r.arm}: ${r.falseBlocks} false block(s)`);
  if (r.over > THRESHOLDS.overCeremony) missed.push(`${r.arm}: ${r.over} docs/logic trial(s) ran UI gates`);
}
if (missed.length) {
  console.error("eval-score: threshold missed");
  for (const m of missed) console.error("  - " + m);
  process.exit(1);
}
console.log("eval-score: PASS (trial thresholds met; not a G9 or release pass)");
