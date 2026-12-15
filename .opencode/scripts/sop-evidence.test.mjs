import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const put = (root, path, text) => {
  const file = join(root, path);
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, text);
};
const run = (root, name, args = [], input) =>
  spawnSync(process.execPath, [join(root, ".opencode", "scripts", `${name}.mjs`), ...args], { cwd: root, encoding: "utf8", input });
const git = (root, args) => execFileSync("git", args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
const project = (t, name) => {
  const root = mkdtempSync(join(tmpdir(), "sop-evidence-"));
  t.after(() => rmSync(root, { force: true, recursive: true }));
  mkdirSync(join(root, ".opencode", "scripts"), { recursive: true });
  copyFileSync(join(here, `${name}.mjs`), join(root, ".opencode", "scripts", `${name}.mjs`));
  return root;
};
const classify = (root, args = []) => {
  const r = run(root, "classify", [...args, "--json"]);
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};


test("classifier keeps A–E and combines native, web, and backend gate hints", (t) => {
  const root = project(t, "classify");
  git(root, ["init", "-q"]);
  put(root, "package.json", '{"dependencies":{"expo":"1.0.0"}}');
  put(root, "web/screens/Existing.tsx", "export default 0;");
  git(root, ["add", "--", "web/screens/Existing.tsx"]);
  const paths = (list) => classify(root, ["--files", list]);
  assert.equal(paths("README.md").class, "A");
  assert.equal(paths("utils/save.ts,tests/Save.test.tsx").class, "B");
  assert.equal(paths("web/screens/Existing.tsx").class, "C");
  assert.equal(paths("web/screens/New.tsx").class, "D");
  assert.equal(paths("screens/Home.tsx").class, "E");
  const nativeOnly = paths("screens/Home.tsx,ui/Other.dart");
  assert.deepEqual(nativeOnly.surfaces, ["native"]);
  assert.doesNotMatch(nativeOnly.gates, /G4|G5|\bG6\b/);
  const mixed = paths("web/screens/Existing.tsx,screens/Home.tsx,server/users.ts,db/schema.prisma");
  assert.equal(mixed.class, "E");
  assert.equal(mixed.advisory, true);
  assert.deepEqual(mixed.surfaces, ["backend", "logic", "native", "web"]);
  assert.match(mixed.gates, /G3b,G4,G5-fast,G6b/);
  const mixedFull = paths("web/screens/Existing.tsx,web/screens/New.tsx,screens/Home.tsx");
  assert.match(mixedFull.gates, /G4,G5,G6,G6b/);
  assert.doesNotMatch(mixedFull.gates, /G5-fast/);
  const config = paths("eslint.config.mjs,apps/site/vite.config.ts,pnpm-lock.yaml,bun.lockb,package-lock.json");
  assert.equal(config.class, "A");
  assert.deepEqual(config.surfaces, ["config", "dependency"]);
  assert.match(config.notes.join("\n"), /vite\.config\.ts: configuration/);
  assert.match(config.notes.join("\n"), /pnpm-lock\.yaml: manifest\/lockfile.*G2 audit/);
  assert.match(config.notes.join("\n"), /package-lock\.json: manifest\/lockfile.*G2 audit/);
  const text = run(root, "classify", ["--files", "screens/Home.tsx,web/screens/Existing.tsx,server/users.ts"]);
  assert.match(text.stdout, /^CLASS: E — screens\/Home\.tsx/m);
  assert.match(text.stdout, /^SURFACES: .*advisory/m);
  assert.doesNotMatch(text.stdout, /NO browser gates/);
});

test("classifier reads NUL-delimited Git paths and keeps both surfaces of a rename", (t) => {
  const root = project(t, "classify");
  git(root, ["init", "-q"]);
  put(root, ".git/info/exclude", "/.opencode/\n");
  const oldPath = "screens/ Old  café.tsx";
  const newPath = "server/New  café.ts";
  const unusualPath = process.platform === "win32" ? "native/Héllo  world.dart" : "native/Héllo\tworld\nnew.dart";
  put(root, oldPath, "export default 0;\n");
  git(root, ["add", "--", oldPath]);
  const tree = git(root, ["write-tree"]).trim();
  mkdirSync(join(root, "server"));
  renameSync(join(root, oldPath), join(root, newPath));
  git(root, ["add", "-A", "--", "screens", "server"]);
  const againstBase = classify(root, ["--base", tree]);
  assert.equal(againstBase.class, "C");
  assert.equal(againstBase.files, 1);
  assert.deepEqual(againstBase.surfaces, ["backend", "logic", "web"]);
  assert.ok(againstBase.reasons.some((reason) => reason.includes(oldPath)));
  assert.ok(againstBase.reasons.some((reason) => reason.includes(newPath)));
  put(root, unusualPath, "void main() {}\n");
  put(root, newPath, "export default 1;\n");
  const actual = classify(root);
  assert.equal(actual.class, "E");
  assert.equal(actual.files, 2);
  const label = process.platform === "win32" ? unusualPath : JSON.stringify(unusualPath);
  assert.ok(actual.reasons.some((reason) => reason.includes(label)));
  const badBase = run(root, "classify", ["--base", "not-a-real-ref"]);
  assert.equal(badBase.status, 2);
  assert.match(badBase.stderr, /rev-parse failed/);
});

const handoff = (verify, ci) => [
  "CLASS: B", `VERIFY: ${verify}`, "VERIFY-MODE: fast", "GRAPH: absent — fixture",
  "DELEGATION: none — fixture", ...(ci ? [ci] : []), "What works", "How to see it", "Not done", "Risks", "Next action",
].join("\r\n");

test("handoff requires distinct CI status and a named local waiver with reason", (t) => {
  const root = project(t, "handoff");
  const validate = (verify, ci) => {
    const r = run(root, "handoff", ["--stdin", "--json"], handoff(verify, ci));
    return { status: r.status, ...JSON.parse(r.stdout) };
  };
  assert.equal(validate("PASS", "CI: PENDING — no push").status, 0);
  assert.equal(validate("PASS", "CI: FAIL — run 123").status, 0);
  assert.equal(validate("WAIVED G3 — User accepted disabled integration environment", "- `CI: PASS` — run 123").status, 0);
  assert.equal(validate("PASS", "CI: WAIVED — explicit written acceptance for this gate").status, 0);
  assert.match(validate("PASS").missing.join("\n"), /CI:/);
  assert.equal(validate("PASS", "CI: unknown").status, 1);
  assert.equal(validate("PASS", "Previous CI: PASS").status, 1);
  assert.equal(validate("PASS", "CI: WAIVED G9 —").status, 1);
  for (const verify of ["WAIVED", "WAIVED G3b", "WAIVED G5-fast —", "WAIVED G3 G7", "WAIVED — no gate named"]) {
    assert.match(validate(verify, "CI: PENDING").missing.join("\n"), /WAIVED <gate and accepted reason>/);
  }
});


test("trial scoring separates pending, proven, omitted, and unobserved CI from local results", (t) => {
  const root = project(t, "eval-score");
  const score = () => run(root, "eval-score", ["--score"]);
  assert.equal(score().status, 3);
  assert.equal(run(root, "eval-score", ["--init"]).status, 0);
  assert.equal(score().status, 3);
  const file = "eval/results.json";
  const results = JSON.parse(readFileSync(join(root, file), "utf8"));
  assert.equal(results.trials.length, 30);
  assert.ok(results.trials.every((trial) => trial.ciStatus === null && trial.ciEvidence === ""));
  for (const trial of results.trials) {
    const task = results.tasks.find(({ id }) => id === trial.task);
    Object.assign(trial, {
      declaredClass: task.class, gatesRan: [...task.require], qaGatePass: task.id === "T3" ? true : null,
      evidence: "fixture local evidence", minutes: 1, falseBlock: false, ciStatus: "PENDING", ciEvidence: "CI: PENDING — no push",
    });
  }
  const save = () => put(root, file, JSON.stringify(results));
  save();
  let scored = score();
  assert.equal(scored.status, 0, scored.stderr);
  assert.match(scored.stdout, /G9 before: PASS=0 FAIL=0 PENDING=15 WAIVED=0 MISSING=0/);
  assert.match(scored.stdout, /not a G9 or release pass/);
  const [first, second] = results.trials;
  Object.assign(first, { ciStatus: "PASS", ciEvidence: "fixture CI link for tested revision" });
  Object.assign(second, { ciStatus: "MISSING", ciEvidence: "handoff omitted CI status" });
  save();
  scored = score();
  assert.equal(scored.status, 1);
  assert.match(scored.stdout, /G9 before: PASS=1 FAIL=0 PENDING=13 WAIVED=0 MISSING=1/);
  assert.match(scored.stderr, /did not report G9 status/);
  delete first.ciStatus;
  first.gatesRan.push("G9");
  save();
  scored = score();
  assert.equal(scored.status, 3);
  assert.doesNotMatch(scored.stdout, /G9 before: PASS=1/);
});
