import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { graphifyIgnoreIssue } from "./graphify-ignore.mjs";

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "graphify-ignore-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  return root;
}

for (const [name, contents, issue] of [
  ["missing", null, /missing/],
  ["starter", "# Graphify ignore — TEMPLATE STARTER.\r\ndist/\r\n", /TEMPLATE STARTER/],
  ["UTF-16 starter", Buffer.from("\uFEFF# TEMPLATE STARTER\r\ndist/\r\n", "utf16le"), /UTF-8/],
  ["empty", "\n", /no exclusion patterns/],
  ["comments and negations only", "# Exclusions\n!docs/\n", /no exclusion patterns/],
  ["configured", "# App exclusions\ndist/\n!dist/README.md\n", null],
]) {
  test(`ignore file: ${name}`, (t) => {
    const root = fixture(t);
    if (contents !== null) writeFileSync(join(root, ".graphifyignore"), contents);
    const actual = graphifyIgnoreIssue(root);
    if (issue) assert.match(actual, issue);
    else assert.equal(actual, null);
  });
}

test("preflight blocks build and refresh until ignore file is configured", (t) => {
  const root = fixture(t);
  const scripts = join(root, ".opencode", "scripts");
  mkdirSync(scripts, { recursive: true });
  for (const file of ["preflight.mjs", "graphify-ignore.mjs", "verify-mode.mjs"]) {
    copyFileSync(new URL(file, import.meta.url), join(scripts, file));
  }
  writeFileSync(join(root, ".graphifyignore"), "# TEMPLATE STARTER\nnode_modules/\n");
  const preflight = (flag) => {
    const { status, stdout, stderr } = spawnSync(process.execPath, [join(scripts, "preflight.mjs"), flag, "--json"], { encoding: "utf8" });
    assert.ok(stdout, stderr);
    return { status, ...JSON.parse(stdout) };
  };

  const firstBuild = preflight("--build");
  assert.equal(firstBuild.status, 3);
  assert.match(firstBuild.graph.token, /^GRAPH: absent.*TEMPLATE STARTER/);
  assert.equal(firstBuild.verifyToken, "VERIFY-MODE: fast");
  const modeFile = join(root, ".opencode", "verify-mode");
  assert.equal(readFileSync(modeFile, "utf8"), "fast\n");
  for (const [stored, effective] of [["ask", "ask"], ["AUTO", "auto"], ["off", "off"], ["invalid", "fast"]]) {
    writeFileSync(modeFile, stored);
    assert.equal(preflight("--build").verifyMode, effective);
    assert.equal(readFileSync(modeFile, "utf8"), stored);
  }

  mkdirSync(join(root, "graphify-out"));
  writeFileSync(join(root, "graphify-out", "graph.json"), '{"nodes":[{}]}');
  const refresh = preflight("--update");
  assert.equal(refresh.status, 3);
  assert.match(refresh.graph.token, /^GRAPH: not usable.*TEMPLATE STARTER/);
  assert.equal(refresh.graph.built, false);

  writeFileSync(join(root, ".graphifyignore"), "node_modules/\n");
  const configured = preflight("--build");
  assert.equal(configured.status, 0);
  assert.equal(configured.graph.token, "GRAPH: 1 nodes");
  assert.equal(configured.graph.issue, null);

  writeFileSync(join(root, "graphify-out", "graph.json"), "{");
  const corrupt = preflight("--build");
  assert.equal(corrupt.status, 3);
  assert.match(corrupt.graph.token, /^GRAPH: not usable.*invalid/);
});
