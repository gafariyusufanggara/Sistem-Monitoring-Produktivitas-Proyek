import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { checksFor, observeMetrics, readOptions } from "./qa-perf.mjs";

const options = { lcp: 2500, cls: 0.1 };
const result = (perf) => ({ perf, a11y: { ok: true, critical: 0, serious: 0 }, consoleErrors: [], failed: [], httpErr: [], overflow: false });

function observe(Observer) {
  const saved = [globalThis.window, globalThis.PerformanceObserver];
  try {
    globalThis.window = {};
    globalThis.PerformanceObserver = Observer;
    observeMetrics();
    return window.__perf;
  } finally { [globalThis.window, globalThis.PerformanceObserver] = saved; }
}

test("artifact identity is optional, with CLI taking precedence over the environment", () => {
  assert.equal(readOptions(["dist"], {}).artifactId, undefined);
  assert.equal(readOptions(["dist"], { QA_ARTIFACT_ID: " sha256:abc " }).artifactId, "sha256:abc");
  assert.equal(readOptions(["dist", "--artifact-id", "candidate-123"], { QA_ARTIFACT_ID: "other" }).artifactId, "candidate-123");
});

test("unavailable observers and absent LCP are incomplete, but a measured CLS of zero passes", () => {
  const unsupported = checksFor(result(observe(undefined)), options, 320);
  assert.deepEqual(unsupported.slice(0, 2).map((c) => [c.pass, c.incomplete]), [[null, true], [null, true]]);
  class LayoutShiftOnly {
    static supportedEntryTypes = ["largest-contentful-paint", "layout-shift"];
    observe({ type }) { if (type !== "layout-shift") throw new Error("unsupported"); }
  }
  const perf = observe(LayoutShiftOnly);
  const checks = checksFor(result(perf), options, 320);
  assert.equal(checks[0].incomplete, true);
  assert.equal(checks[1].pass, true);
  assert.equal(checksFor(result({ ...perf, supported: { lcp: true, cls: true } }), options, 320)[0].detail, "no metric recorded");
});

test("metrics strictly at their limits fail rather than being marked incomplete", () => {
  const checks = checksFor(result({ lcp: 2500, cls: 0.1, supported: { lcp: true, cls: true } }), options, 320);
  assert.deepEqual(checks.slice(0, 2).map((c) => [c.pass, c.incomplete]), [[false, undefined], [false, undefined]]);
});

test("a CLI failure replaces stale PASS evidence and preserves only an explicitly supplied artifact ID", (t) => {
  const root = mkdtempSync(join(tmpdir(), "qa-perf-test-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const scripts = join(root, ".opencode", "scripts");
  mkdirSync(scripts, { recursive: true });
  for (const name of ["qa-perf.mjs", "qa-viewports.mjs"]) copyFileSync(new URL(name, import.meta.url), join(scripts, name));
  const statusPath = join(root, ".opencode", "perf-status.json");
  writeFileSync(statusPath, '{"ok":true}');
  for (const artifactId of ["sha256:abc", undefined]) {
    const child = spawnSync(process.execPath, [join(scripts, "qa-perf.mjs"), "not-built", ...(artifactId ? ["--artifact-id", artifactId] : [])], { env: { ...process.env, QA_ARTIFACT_ID: "" }, encoding: "utf8" });
    assert.equal(child.status, 2, child.stderr);
    const status = JSON.parse(readFileSync(statusPath, "utf8"));
    assert.equal(status.ok, false);
    assert.equal(status.incomplete, true);
    assert.equal(status.artifactId, artifactId);
  }
});
