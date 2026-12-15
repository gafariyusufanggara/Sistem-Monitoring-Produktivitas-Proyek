#!/usr/bin/env node
/**
 * Block commits with missing or stale UI/backend evidence. QA hashes the
 * worktree; accept that evidence only if its covered inputs match the index.
 */
import { spawnSync } from "node:child_process";
import { lstatSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, extname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { hashInputs, hashWithExts, listHashInputs, skipsHashDir, UI_EXTS, UI_INPUT_EXTS } from "./lib-gate-hash.mjs";
import { viewportPolicyPath } from "./qa-viewports.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const BACKEND_EXTS = new Set([".mjs", ".js", ".cjs", ".ts", ".py", ".go", ".rs", ".sql", ".json"]);
const API_CONFIG = "qa-api.config.json";
const posix = (p) => p.split(sep).join("/");
const rel = (p) => posix(relative(root, p));
const inScope = (file, target) => !target || file === target || file.startsWith(`${target}/`);
const dirsOf = (file) => file.split("/").slice(0, -1);
const isProduct = (file) => !dirsOf(file).some(skipsHashDir);
const hasExt = (file, exts) => exts.has(extname(file).toLowerCase());
const covers = (file, targets, exts) => hasExt(file, exts) && targets.some((target) => {
  if (!inScope(file, target)) return false;
  if (file === target) return true;
  const inner = file.slice(target.length ? target.length + 1 : 0);
  return !dirsOf(inner).some(skipsHashDir);
});
const label = (path) => JSON.stringify(path || ".");
const fail = (why) => { throw new Error(why); };

function git(args, input) {
  const { status, signal, error, stdout, stderr } = spawnSync("git", args, {
    cwd: root, input, maxBuffer: 32 * 1024 * 1024,
  });
  if (error || status !== 0) {
    fail(`git ${args[0]} failed: ${error?.message || stderr?.toString().trim() || signal || `exit ${status}`}`);
  }
  return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(stdout);
}

function gitPaths(args) {
  const data = git(args);
  if (!data) return [];
  if (!data.endsWith("\0")) fail(`git ${args[0]} returned incomplete path data`);
  return data.slice(0, -1).split("\0");
}

function readStatus(path) {
  try { return JSON.parse(readFileSync(path, "utf8")); } catch { return null; }
}

function worktreeStat(path) {
  try { return lstatSync(join(root, path)); } catch (error) {
    if (!["ENOENT", "ENOTDIR"].includes(error.code)) throw error;
  }
}

function requireRegularPath(path) {
  // Hash traversal ignores symlinks below directories; do not let an explicit
  // target or config follow an external or non-indexed directory through one.
  const parts = path.split("/");
  for (let i = 1; i <= parts.length; i++) {
    if (worktreeStat(parts.slice(0, i).join("/"))?.isSymbolicLink()) {
      fail(`cannot verify symlink ${label(path)} against the index`);
    }
  }
}

// --stdin-paths takes Git C-quoted paths, not NUL-delimited input. Octal-quote
// control bytes so even names with embedded line breaks stay one record.
const quoteGit = (path) => `"${path.replace(/["\\\x00-\x1f\x7f]/g, (c) =>
  c === '"' || c === "\\" ? `\\${c}` : `\\${c.charCodeAt(0).toString(8).padStart(3, "0")}`)}"`;

function requireMatchingInputs(targets, exts, extra, index, dirty) {
  const files = new Set(listHashInputs(targets.map((target) => join(root, target)), exts, { strict: true }).map(rel));
  for (const file of extra) {
    requireRegularPath(file);
    const stat = worktreeStat(file);
    if (stat && !stat.isFile()) fail(`worktree input ${label(file)} is not a regular file`);
    if (stat) files.add(file);
  }
  const mismatch = (file) => fail(`worktree input ${label(file)} differs from the index; stage the intended inputs or set aside unrelated edits, then rerun the gate`);

  // Check both directions: the scanner sees even ignored inputs while the
  // index supplies inputs missing from the worktree (e.g. unstaged deletions).
  for (const file of index.keys()) {
    if ((covers(file, targets, exts) || extra.includes(file)) && !files.has(file)) mismatch(file);
  }
  const paths = [...files];
  for (const file of paths) {
    if (!index.get(file)?.regular || dirty.has(file)) mismatch(file);
  }
  if (!paths.length) return;

  // Hash the files as Git would stage them (e.g. normalizing CRLF on Windows).
  // Unlike git diff alone, this checks contents even for assume-unchanged or
  // skip-worktree entries, and does not rely on cached stat information.
  const hashes = git(["hash-object", "--stdin-paths"], paths.map(quoteGit).join("\n") + "\n").trimEnd().split("\n");
  if (hashes.length !== paths.length) fail("git hash-object returned incomplete input hashes");
  paths.forEach((file, i) => { if (index.get(file).oid !== hashes[i].trimEnd()) mismatch(file); });
}

function checkBackend(dir, index, dirty) {
  const config = dir ? `${dir}/${API_CONFIG}` : API_CONFIG;
  try {
    if (!index.get(config)?.regular) fail(`backend config ${label(config)} is missing from the index; stage the required QA contract`);
    if (dir) requireRegularPath(dir);
    requireMatchingInputs([dir], BACKEND_EXTS, [config], index, dirty);
    const key = encodeURIComponent((dir || "root").replace(/\\/g, "/"));
    const status = readStatus(join(root, ".opencode", "api-status", `${key}.json`));
    if (!status) fail(`backend inputs changed but no backend gate has run for ${label(dir)}`);
    if (status.tool !== "qa-api") fail("the backend status file was not written by qa-api");
    if (typeof status.dir !== "string" || resolve(root, status.dir) !== join(root, dir)) {
      fail("the last backend gate ran on a different directory");
    }
    if (status.ok !== true) fail("the last backend gate did not pass");
    const { hash } = hashWithExts([join(root, dir)], root, BACKEND_EXTS, { strict: true });
    if (status.srcHash !== hash) fail("backend input changed since the last clean gate (stale PASS)");
    let cfg;
    try { cfg = JSON.parse(git(["cat-file", "blob", index.get(config).oid])); }
    catch { fail(`staged backend config ${label(config)} could not be read as JSON`); }
    if (!cfg || typeof cfg !== "object" || Array.isArray(cfg)) {
      fail(`staged backend config ${label(config)} must contain an object`);
    }
    const coverageMin = cfg.coverageMin ?? 70;
    if (!Number.isFinite(coverageMin) || coverageMin < 0 || coverageMin > 100) {
      fail("staged backend coverageMin must be a number from 0 to 100");
    }
    if (status.coverageMin !== coverageMin) fail("backend evidence coverageMin does not match the staged config");
  } catch (error) {
    fail(`${error.message}\n  Run: node .opencode/scripts/qa-api.mjs --dir ${label(dir)}`);
  }
}

function designTargets(targets) {
  if (!Array.isArray(targets) || !targets.length) fail("invalid design gate targets");
  return targets.map((target) => {
    if (typeof target !== "string" || !target || target.includes("\0")) fail("invalid design gate target");
    const p = relative(root, resolve(root, target));
    if (isAbsolute(p) || p === ".." || p.startsWith(`..${sep}`) || (p && !isProduct(`${posix(p)}/`))) {
      fail(`design gate target ${label(target)} is outside product coverage`);
    }
    if (p) requireRegularPath(posix(p));
    return posix(p);
  });
}

function checkUI(uiStaged, status, index, dirty) {
  try {
    if (!status) fail("no design gate has run (gate-status.json missing or unreadable)");
    if (status.tool !== "qa-gate") fail("gate-status.json was not written by qa-gate");
    if (status.ok !== true) fail("the last design gate did not pass");

    const allowStatic = process.env.PRECOMMIT_ALLOW_STATIC === "1";
    if (status.renderRan !== true && !allowStatic) {
      fail("the last design gate was static-only (render tier did not run) — not valid evidence for a UI commit");
    }
    const scope = designTargets(status.targets ?? ["."]);
    const outside = uiStaged.filter((file) => !covers(file, scope, UI_INPUT_EXTS));
    if (outside.length) fail(`staged UI inputs outside the clean gate's scope: ${outside.slice(0, 6).map(label).join(", ")}`);

    requireMatchingInputs(scope, UI_INPUT_EXTS, [viewportPolicyPath], index, dirty);
    const { hash } = hashInputs(scope.map((target) => join(root, target)), root, undefined, { strict: true });
    if (status.inputHash !== hash) fail("UI or viewport policy changed since the last clean gate (stale PASS)");
    if (status.renderRan !== true) {
      console.error("precommit-gate: WARNING — committing on a static-only gate (PRECOMMIT_ALLOW_STATIC=1).");
      console.error("  The render tier did NOT run; page-only gates (overflow/sticky/fold) are unverified.");
    }
    console.log("precommit-gate: OK — design gate clean, inputs match.");
  } catch (error) {
    fail(`${error.message}\n  Run: node .opencode/scripts/qa-gate.mjs`);
  }
}

function main() {
  // Disabling rename detection reports both endpoints as delete/add, including
  // a move out of a gated path. Deletions and type changes are inputs too.
  const diff = ["diff", "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z"];
  const staged = gitPaths([...diff, "--cached", "--"]);
  const product = staged.filter(isProduct);
  const uiStaged = product.filter((file) => hasExt(file, UI_EXTS));
  const policyStaged = staged.includes(viewportPolicyPath);
  const backendStaged = product.filter((file) => hasExt(file, BACKEND_EXTS));
  const scriptStaged = product.filter((file) => !hasExt(file, UI_EXTS) && hasExt(file, UI_INPUT_EXTS));
  if (!uiStaged.length && !policyStaged && !backendStaged.length && !scriptStaged.length) return;

  const index = new Map();
  for (const record of gitPaths(["ls-files", "--stage", "--full-name", "-z", "--"])) {
    const tab = record.indexOf("\t");
    const header = /^([0-7]{6}) ([0-9a-f]{40}|[0-9a-f]{64}) ([0-3])$/.exec(record.slice(0, tab));
    if (!header || tab < 0 || !record.slice(tab + 1)) fail("git ls-files returned an invalid index entry");
    index.set(record.slice(tab + 1), { oid: header[2], regular: header[3] === "0" && /^100(644|755)$/.test(header[1]) });
  }

  // A declared backend can only be affected by its own config changing or by
  // staged inputs beneath it. Walk those ancestors (no depth limit); consider
  // both snapshots so deleting or leaving a config unstaged cannot hide it.
  const backendDirs = new Set();
  const seen = new Set();
  for (const file of backendStaged) {
    const parts = file.split("/");
    parts.pop();
    while (true) {
      const dir = parts.join("/");
      if (seen.has(dir)) break;
      seen.add(dir);
      const config = dir ? `${dir}/${API_CONFIG}` : API_CONFIG;
      if (index.has(config) || staged.includes(config) || worktreeStat(config)) backendDirs.add(dir);
      if (!parts.length) break;
      parts.pop();
    }
  }

  const status = (uiStaged.length || policyStaged || scriptStaged.length)
    ? readStatus(join(root, ".opencode", "gate-status.json")) : null;
  if (scriptStaged.length && status?.tool === "qa-gate" && status.targets) {
    // A prior explicit app target can classify ambiguous JS/TS paths, even
    // when the evidence itself is stale. Never use a default/root scan for
    // classification, and don't infer UI for a declared backend's paths.
    let explicit = [];
    try { explicit = designTargets(status.targets).filter(Boolean); } catch { /* not an authoritative scope */ }
    for (const file of scriptStaged) {
      if (explicit.length && covers(file, explicit, UI_INPUT_EXTS) &&
        ![...backendDirs].some((dir) => inScope(file, dir))) uiStaged.push(file);
    }
  }
  const checkDesign = uiStaged.length || policyStaged;
  if (!backendDirs.size && !checkDesign) return;
  const dirty = new Set(gitPaths([...diff, "--"]));
  for (const dir of backendDirs) checkBackend(dir, index, dirty);
  if (checkDesign) checkUI(uiStaged, status, index, dirty);
}

try {
  main();
} catch (error) {
  console.error(`precommit-gate: BLOCKED — ${error.message}`);
  process.exitCode = 1;
}
