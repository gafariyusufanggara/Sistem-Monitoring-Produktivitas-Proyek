import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "qa-gate-test-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const scripts = join(root, ".opencode", "scripts");
  const hallmark = join(root, ".opencode", "skills", "hallmark", "scripts");
  mkdirSync(scripts, { recursive: true });
  mkdirSync(hallmark, { recursive: true });
  for (const name of ["qa-gate.mjs", "qa-viewports.mjs", "lib-gate-hash.mjs"]) {
    copyFileSync(new URL(name, import.meta.url), join(scripts, name));
  }
  writeFileSync(join(root, "index.html"), "<h1>Test</h1>");
  const statusPath = join(root, ".opencode", "gate-status.json");
  const linter = join(hallmark, "sloplint.mjs");
  return {
    statusPath,
    run: (...args) => spawnSync(process.execPath, [join(scripts, "qa-gate.mjs"), "index.html", ...args], { cwd: root, encoding: "utf8" }),
    report: (summary, exit = 0, setup = "") => writeFileSync(linter, `${setup}\nconsole.log(JSON.stringify({summary: ${JSON.stringify(summary)}})); process.exitCode = ${exit};`),
  };
}

test("diagnostic runs leave final G4 evidence intact regardless of the result", (t) => {
  const { statusPath, run, report } = fixture(t);
  report({ fails: 0, reflex: 0, render: "ran" });
  assert.equal(run().status, 0);
  const baseline = readFileSync(statusPath, "utf8");
  assert.equal(JSON.parse(baseline).renderRan, true);
  report({ fails: 1, reflex: 0, render: "off" }, 1);
  const diagnostic = run("--no-status", "--static");
  assert.equal(diagnostic.status, 1);
  assert.match(diagnostic.stdout, /FAIL.*diagnostic only/);
  assert.equal(readFileSync(statusPath, "utf8"), baseline);
});

test("missing render data is not render evidence", (t) => {
  const { statusPath, run, report } = fixture(t);
  report({ fails: 0, reflex: 0 });
  const result = run();
  assert.equal(result.status, 3);
  assert.match(result.stdout, /INCOMPLETE/);
  const status = JSON.parse(readFileSync(statusPath, "utf8"));
  assert.equal(status.ok, false);
  assert.equal(status.renderRan, false);
});

test("a run cannot save a PASS for inputs changed during render", (t) => {
  const { statusPath, run, report } = fixture(t);
  report({ fails: 0, reflex: 0, render: "ran" });
  assert.equal(run().status, 0);
  const baseline = readFileSync(statusPath, "utf8");
  report({ fails: 0, reflex: 0, render: "ran" }, 0, 'import {writeFileSync} from "node:fs"; writeFileSync("index.html", "<h1>Changed</h1>");');
  const result = run();
  assert.equal(result.status, 3);
  assert.match(result.stderr, /inputs changed/);
  assert.equal(readFileSync(statusPath, "utf8"), baseline);
});

test("static mode rejects flags that start rendering", (t) => {
  const { run, report } = fixture(t);
  report({ fails: 0, reflex: 0, render: "off" });
  for (const flags of [["--url", "http://127.0.0.1:3000"], ["--render"]]) {
    const result = run("--no-status", "--static", ...flags);
    assert.equal(result.status, 2);
    assert.match(result.stderr, /--static cannot be combined/);
  }
});
