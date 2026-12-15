import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { hashInputs, hashWithExts } from "./lib-gate-hash.mjs";

const scripts = dirname(fileURLToPath(import.meta.url));
const env = { ...process.env };
for (const key of Object.keys(env)) {
  if (key.startsWith("GIT_") || key === "PRECOMMIT_ALLOW_STATIC") delete env[key];
}
const policy = "docs/qa-viewports.json";

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "precommit-gate-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const git = (...args) => {
    const result = spawnSync("git", args, { cwd: root, env, encoding: "utf8" });
    assert.equal(result.status, 0, `${args.join(" ")}: ${result.error || result.stderr}`);
  };
  git("init", "-q");
  git("config", "user.name", "Gate Fixture");
  git("config", "user.email", "fixture@example.invalid");
  git("config", "core.autocrlf", "false");
  git("config", "commit.gpgsign", "false");
  const localScripts = join(root, ".opencode", "scripts");
  mkdirSync(localScripts, { recursive: true });
  git("config", "core.hooksPath", localScripts);
  for (const script of ["precommit-gate.mjs", "lib-gate-hash.mjs", "qa-viewports.mjs"]) {
    cpSync(join(scripts, script), join(localScripts, script));
  }
  const write = (file, contents) => {
    const path = join(root, file);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, contents);
  };
  const stage = (...files) => git("add", "--", ...files);
  const baseline = (files) => {
    for (const [file, contents] of Object.entries(files)) write(file, contents);
    stage(...Object.keys(files));
    git("commit", "-qm", "fixture baseline");
  };
  const verify = (message, extraEnv) => {
    const result = spawnSync(process.execPath, [join(localScripts, "precommit-gate.mjs")], {
      cwd: root, env: { ...env, ...extraEnv }, encoding: "utf8",
    });
    const output = result.stdout + result.stderr;
    assert.equal(result.status, message instanceof RegExp ? 1 : 0, output);
    if (message) assert.match(output, message);
    return output;
  };
  const uiStatus = (targets = ["ui"], renderRan = true) => {
    // Synthetic UI record for this fixture only; not evidence from a browser run.
    write(".opencode/gate-status.json", JSON.stringify({
      tool: "qa-gate", ok: true, renderRan, targets,
      inputHash: hashInputs(targets.map((target) => join(root, target)), root).hash,
    }));
  };
  return { root, git, write, stage, baseline, verify, uiStatus };
}

const differs = /BLOCKED.*worktree.*index/i;

for (const change of ["modified", "deleted", "renamed", "untracked", "ignored"]) {
  test(`UI evidence rejects a ${change} input elsewhere in its covered scope`, (t) => {
    const f = fixture(t);
    f.baseline({ "ui/a.html": "<main>old</main>", "ui/b.css": ":root {}", ".gitignore": "scratch.css\n" });
    f.write("ui/a.html", "<main>staged</main>");
    f.stage("ui/a.html");
    if (["deleted", "renamed"].includes(change)) rmSync(join(f.root, "ui/b.css"));
    if (change === "modified") f.write("ui/b.css", "p {}");
    if (["renamed", "untracked"].includes(change)) f.write("ui/new.css", "q {}");
    if (change === "ignored") f.write("ui/scratch.css", "q {}");
    f.uiStatus();
    f.verify(differs);
  });
}

test("an explicit non-root design target gates JS-only changes, without using root evidence to classify backend code", (t) => {
  const f = fixture(t);
  f.baseline({ "ui/app.js": "console.log('old');", "ui/index.html": "<main>Fixture</main>", "server/main.js": "export {};" });
  f.uiStatus(["."]);
  f.write("server/main.js", "export const fixture = true;");
  f.stage("server/main.js");
  f.verify(null);
  f.uiStatus();
  f.write("ui/app.js", "console.log('staged');");
  f.stage("ui/app.js");
  f.verify(/BLOCKED.*stale PASS/);
  f.uiStatus();
  f.write("ui/extra.ts", "export {};");
  f.verify(differs);
});

test("UI evidence rejects additional edits to a staged path even with the static override", (t) => {
  const f = fixture(t);
  f.baseline({ "ui/a.html": "old" });
  f.write("ui/a.html", "staged");
  f.stage("ui/a.html");
  f.write("ui/a.html", "worktree");
  f.uiStatus(undefined, false);
  f.verify(differs, { PRECOMMIT_ALLOW_STATIC: "1" });
});

test("a scoped UI gate permits unrelated work and preserves the explicit static override", (t) => {
  const f = fixture(t);
  f.baseline({ "ui/a.html": "old", "other/a.html": "unrelated" });
  f.write("ui/a.html", "staged");
  f.stage("ui/a.html");
  f.write("other/a.html", "unrelated dirty input");
  f.write("ui/notes.md", "another ticket");
  f.stage("ui/notes.md");
  f.uiStatus(undefined, false);
  f.verify(/BLOCKED.*static-only/);
  assert.match(f.verify(null, { PRECOMMIT_ALLOW_STATIC: "1" }), /WARNING.*static-only/);
  f.stage("other/a.html");
  f.verify(/BLOCKED.*outside/i, { PRECOMMIT_ALLOW_STATIC: "1" });
});

test("UI trigger handles Unicode paths, deletion and renaming out of coverage", (t) => {
  const f = fixture(t);
  const file = "ui/café view.html";
  f.baseline({ [file]: "old", "ui/other.css": ":root {}" });
  f.write(file, "edited");
  f.stage(file);
  f.verify(/BLOCKED.*no design gate/);
  f.git("mv", "--", file, "ui/moved.md");
  f.uiStatus();
  f.verify(null);
  f.git("reset", "--hard", "-q", "HEAD");
  f.uiStatus();
  f.git("rm", "--", file);
  f.verify(/BLOCKED.*stale PASS/);
});

test("a staged non-UI ticket does not activate a dirty UI scope or dev tooling checks", (t) => {
  const f = fixture(t);
  f.write("notes.md", "ticket");
  f.write("ui/a.html", "untracked");
  f.write(".opencode/skills/example/demo.html", "tooling");
  f.write(".opencode/scripts/tool.js", "fixture");
  f.write("qa-api.config.json", "invalid fixture contract");
  f.stage("notes.md", ".opencode/skills/example/demo.html", ".opencode/scripts/tool.js");
  f.verify(null);
});

test("viewport policy must match the index even when ignored or staged as deleted", (t) => {
  const f = fixture(t);
  f.baseline({ "ui/a.html": "old", ".gitignore": `${policy}\n` });
  f.write("ui/a.html", "staged");
  f.stage("ui/a.html");
  f.write(policy, '{"mode":"responsive"}');
  f.uiStatus();
  f.verify(differs);
  f.git("add", "-f", "--", policy);
  f.verify(null);
  f.git("rm", "--cached", "--", policy);
  f.verify(differs);
});

test("a config in the worktree alone cannot satisfy staged backend changes", (t) => {
  const f = fixture(t);
  f.write("server/main.js", "export {};");
  f.stage("server/main.js");
  f.write("server/qa-api.config.json", "invalid fixture contract");
  f.verify(/BLOCKED.*backend.*config.*index/i);
});

test("staged backend config additions, edits, renames and deletions activate the gate", (t) => {
  const f = fixture(t);
  const config = "server/qa-api.config.json";
  f.write(config, "{}");
  f.stage(config);
  f.verify(/BLOCKED.*no backend gate/);
  f.git("commit", "-qm", "fixture contract");
  f.write(config, "{\"changed\":true}");
  f.stage(config);
  f.verify(/BLOCKED.*no backend gate/);
  f.git("reset", "--hard", "-q", "HEAD");
  f.git("mv", "--", config, "server/retired.json");
  f.verify(/BLOCKED.*backend.*config.*index/i);
  f.git("reset", "--hard", "-q", "HEAD");
  f.git("rm", "--", config);
  f.verify(/BLOCKED.*backend.*config.*index/i);
});

test("backend discovery handles deep contracts nested under another backend", (t) => {
  const f = fixture(t);
  const dir = "outer/services/nested/deep/api";
  f.baseline({ "outer/qa-api.config.json": "{}", [`${dir}/qa-api.config.json`]: "{}" });
  const source = `${dir}/main.js`;
  f.write(source, "export {};");
  f.stage(source);
  f.verify(new RegExp(`no backend gate.*${dir}`));
});

test("backend diffs match the QA hash scope, including JSON inputs and unstaged config changes", (t) => {
  const f = fixture(t);
  const config = "server/qa-api.config.json";
  f.baseline({ [config]: "{}", "server/settings.json": "{}" });
  f.write("server/settings.json", "{\"staged\":true}");
  f.stage("server/settings.json");
  f.write(config, "{\"unstaged\":true}");
  f.verify(differs);
});

for (const [label, cfg, floor] of [["default", {}, 70], ["custom", { coverageMin: 82.5 }, 82.5]]) {
  test(`backend evidence must match the ${label} coverage floor`, (t) => {
    const f = fixture(t);
    const config = "server/qa-api.config.json";
    f.write(config, JSON.stringify(cfg));
    f.stage(config);

    const dir = join(f.root, "server");
    const srcHash = hashWithExts([dir], f.root, new Set([".json"])).hash;
    const evidence = (coverageMin) => f.write(".opencode/api-status/server.json", JSON.stringify({
      tool: "qa-api", ok: true, dir, srcHash, coverage: 100, coverageMin,
    }));
    for (const other of [floor - 1, floor + 1, String(floor), undefined]) {
      evidence(other);
      f.verify(/BLOCKED.*coverageMin does not match the staged config/i);
    }
    evidence(floor);
    f.verify(null);
  });
}

test("a Git inspection error blocks instead of allowing the commit", (t) => {
  const f = fixture(t);
  f.verify(/BLOCKED.*git/i, { GIT_INDEX_FILE: join(f.root, ".git") });
});
