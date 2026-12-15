import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { loadViewportPolicy, viewportPolicyPath } from "./qa-viewports.mjs";
import { hashInputs } from "./lib-gate-hash.mjs";

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "qa-viewports-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, "docs"));
  return { root, file: join(root, viewportPolicyPath) };
}

test("missing and explicit responsive policy preserve existing viewport coverage", (t) => {
  const { root, file } = fixture(t);
  const fallback = loadViewportPolicy(root);
  assert.equal(fallback.source, "default");
  assert.equal(fallback.minWidth, 320);
  assert.deepEqual(fallback.fast, [{ width: 1280, height: 800 }]);
  assert.deepEqual(fallback.full, [
    { width: 320, height: 800 }, { width: 768, height: 1024 },
    { width: 1280, height: 800 }, { width: 1440, height: 900 },
  ]);
  writeFileSync(file, '\uFEFF{"mode":"responsive"}');
  assert.deepEqual(loadViewportPolicy(root), { ...fallback, source: viewportPolicyPath });
});

test("desktop-only tests supported widths and invalidates prior G4 evidence", (t) => {
  const { root, file } = fixture(t);
  const before = hashInputs([root], root).hash;
  for (const minWidth of [1024, 1280, 1366, 1440]) {
    writeFileSync(file, JSON.stringify({ mode: "desktop-only", minWidth }));
    const policy = loadViewportPolicy(root);
    assert.equal(policy.minWidth, minWidth);
    assert.ok([...policy.fast, ...policy.full].every(({ width }) => width >= minWidth));
    assert.equal(policy.full[0].width, minWidth);
    assert.notEqual(hashInputs([root], root).hash, before);
  }
  rmSync(file);
  assert.equal(hashInputs([root], root).hash, before);
});

test("invalid policies fail instead of silently narrowing coverage", (t) => {
  const { root, file } = fixture(t);
  for (const raw of ['{', 'null', '[]', '{}', '{"mode":"desktop-first"}', '{"mode":"desktop-only"}',
    '{"mode":"desktop-only","minWidth":320}', '{"mode":"desktop-only","minWidth":"1280"}',
    '{"mode":"desktop-only","minWidth":1441}', '{"mode":"responsive","minWidth":1280}']) {
    writeFileSync(file, raw);
    assert.throws(() => loadViewportPolicy(root), /docs\/qa-viewports\.json/);
  }
});
