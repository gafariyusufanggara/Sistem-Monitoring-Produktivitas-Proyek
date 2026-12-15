import assert from "node:assert/strict";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { pathToFileURL } from "node:url";

test("QA reminders stay quiet in fast and off modes on both runtimes", async (t) => {
  const directory = mkdtempSync(join(tmpdir(), "qa-gate-guard-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const opencode = join(directory, ".opencode");
  const plugins = join(opencode, "plugins");
  const scripts = join(opencode, "scripts");
  mkdirSync(plugins, { recursive: true });
  mkdirSync(scripts);
  writeFileSync(join(opencode, "package.json"), '{"type":"module"}');
  const plugin = join(plugins, "qa-gate-guard.js");
  copyFileSync(new URL("../plugins/qa-gate-guard.js", import.meta.url), plugin);
  copyFileSync(new URL("./verify-mode.mjs", import.meta.url), join(scripts, "verify-mode.mjs"));
  const { default: guard } = await import(pathToFileURL(plugin).href);
  writeFileSync(join(directory, "index.html"), "<h1>Test</h1>");
  const path = join(directory, ".opencode", "verify-mode");
  const v1 = (await guard.server({ directory }))["tool.execute.before"];
  let v2;
  await guard.setup({ location: { directory }, tool: { hook: (_, fn) => { v2 = fn; } } });
  const command = "git status";
  for (const mode of [null, "fast", "off", "invalid", "auto"]) {
    if (mode !== null) writeFileSync(path, mode);
    const output = { args: { command } };
    await v1({ tool: "bash" }, output);
    const event = { tool: "shell", sessionID: "test", input: { command } };
    await v2(event);
    for (const actual of [output.args.command, event.input.command]) {
      if (mode === "auto") assert.match(actual, /\[qa-gate\]/);
      else assert.equal(actual, command);
    }
  }
});
