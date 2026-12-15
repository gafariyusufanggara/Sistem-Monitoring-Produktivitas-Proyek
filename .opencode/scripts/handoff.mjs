#!/usr/bin/env node
/**
 * handoff.mjs — validate a handoff document against Gate 8 + the model-independent
 * tokens (CLASS:, VERIFY:, VERIFY-MODE:, GRAPH:, DELEGATION:, CI:).
 *
 * Why this exists: the SOP asks the agent to "report in this order" and to add a
 * VERIFY: line. Prose rules like this are skipped differently by each model.
 * This script turns them into a check: it reads the handoff and exits non-zero
 * on a missing token or section, naming exactly what is missing.
 *
 * It checks EVIDENCE PRESENCE, not correctness: it cannot verify that a pasted
 * PASS line is real. That is the reviewer's job (Gate 7). It closes the cheaper
 * gap — "the agent forgot a required field", invisible in prose, visible here.
 *
 * Usage:
 *   node .opencode/scripts/handoff.mjs <file>            # check a handoff file
 *   node .opencode/scripts/handoff.mjs --stdin           # read from stdin
 *   node .opencode/scripts/handoff.mjs <file> --json
 *   node .opencode/scripts/handoff.mjs <file> --class B  # require DELEGATION for class B+
 *                                                        # (or let it read CLASS: from the doc)
 *
 * Exit: 0 = all required tokens present · 1 = missing (each named) · 2 = cannot read.
 */
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");
const argv = process.argv.slice(2);
const jsonOut = argv.includes("--json");
const fromStdin = argv.includes("--stdin");
const classIdx = argv.indexOf("--class");
const classArg = classIdx >= 0 ? (argv[classIdx + 1] || "").toUpperCase() : null;
const fileArg = argv.find((a, i) => {
  if (a.startsWith("--")) return false;
  if (classIdx >= 0 && i === classIdx + 1) return false; // the --class value
  return true;
});

let text;
if (fromStdin) {
  try {
    text = readFileSync(0, "utf8");
  } catch {
    console.error("handoff: cannot read stdin");
    process.exit(2);
  }
} else {
  if (!fileArg) {
    console.error("usage: handoff.mjs <file> | --stdin [--class A-E] [--json]");
    process.exit(2);
  }
  const p = existsSync(fileArg) ? fileArg : resolve(root, fileArg);
  if (!existsSync(p)) {
    console.error(`handoff: cannot read ${fileArg}`);
    process.exit(2);
  }
  text = readFileSync(p, "utf8");
}

// --- required tokens --------------------------------------------------------
const missing = [];
const present = [];
const need = (label, re) => {
  if (re.test(text)) present.push(label);
  else missing.push(label);
};

const statusLine = (label, values) => {
  const re = new RegExp(`^[ \\t]*(?:[-*+] +)?\\x60?${label}:[ \\t]*(${values})\\x60?(?=$|[ \\t\\r:—–])[ \\t:—–-]*(.*)$`, "im");
  return text.match(re);
};
const field = (label, ok) => (ok ? present : missing).push(label);
const trimSeparators = (value) => value.replace(/^[\s—–:;.,_`()[\]-]+|[\s—–:;.,_`()[\]-]+$/g, "");
const hasReason = (value) => {
  const reason = trimSeparators(value);
  return /[\p{L}\p{N}]/u.test(reason) && !/^(?:reason|tbd|todo|n\/?a|none|pending|waived)$/i.test(reason);
};
const classMatch = statusLine("CLASS", "[A-E]");
const cls = classArg || (classMatch ? classMatch[1].toUpperCase() : null);
const verify = statusLine("VERIFY", "PASS|DEFERRED|LINT-ONLY|WAIVED");
const ci = statusLine("CI", "PASS|FAIL|PENDING|WAIVED");

field("CLASS: <A-E>", classMatch);
field("VERIFY: <PASS|DEFERRED|LINT-ONLY|WAIVED>", verify);
field("CI: <PASS|FAIL|PENDING|WAIVED>", ci);
if (verify?.[1].toUpperCase() === "WAIVED") {
  const reason = verify[2];
  const gate = /\bG(?:3B|6B|[0-9])(?:-fast)?\b/i;
  field("VERIFY: WAIVED <gate and accepted reason>", gate.test(reason) && hasReason(reason.replace(/\bG(?:3B|6B|[0-9])(?:-fast)?\b/gi, "")));
}
if (ci?.[1].toUpperCase() === "WAIVED") {
  const reason = trimSeparators(ci[2]).replace(/^G9\b[\s—–:;.,-]*/i, "");
  field("CI: WAIVED <accepted reason>", hasReason(reason));
}
need("VERIFY-MODE: <fast|auto|ask|off>", /^[ \t]*VERIFY-MODE:[ \t]*(fast|auto|ask|off)[ \t]*\r?$/im);

// GRAPH token is required unless the class is A (docs-only: no codebase question).
if (cls !== "A") need("GRAPH: <n nodes|present|absent <reason>>", /GRAPH:\s*\S/i);

// DELEGATION is required when the change is not a single file: class B+ implies
// >1 concern in practice; we ask for the line whenever class is B/C/D/E so a
// skipped subagent has to be named, not hidden.
if (cls && ["B", "C", "D", "E"].includes(cls)) {
  need("DELEGATION: <who spawned | explained-why-not>", /DELEGATION:\s*\S/i);
}

// Gate 8 sections (loose: any line that starts with the label).
const SECTIONS = [
  ["what works", /(what (now )?works|shipped)\b/i],
  ["how to see it", /(how to see|see it|to see it)\b/i],
  ["not done", /(not done|deliberately not|not implemented)\b/i],
  ["risks", /\brisks?\b/i],
  ["next action", /\bnext\b/i],
];
for (const [label, re] of SECTIONS) need(`section: ${label}`, re);

// --- report -----------------------------------------------------------------
const ok = missing.length === 0;
if (jsonOut) {
  console.log(JSON.stringify({ ok, class: cls, present, missing }, null, 2));
} else if (ok) {
  console.log(`handoff: PASS — all required tokens and sections present (class ${cls || "?"}).`);
  console.log("         Note: presence only. Real evidence is audited at Gate 7.");
} else {
  console.error(`handoff: ${missing.length} missing:`);
  for (const m of missing) console.error(`  - ${m}`);
  console.error("Gate 8 requires every field; a handoff is not Done without them.");
}
process.exit(ok ? 0 : 1);
