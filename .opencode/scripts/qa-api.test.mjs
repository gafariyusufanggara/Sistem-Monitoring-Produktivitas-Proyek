import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

const marker = "qa-api-fixture-private-value";
const smoke = [
  { path: "/items", expect: 200 },
  { method: "POST", path: "/items", body: {}, expect: 400 },
  { path: "/items/missing", expect: 404 },
];
const auth = { path: "/admin", expect: 401 };
const defaultConfig = {
  test: ["node", "runner.mjs", "test"],
  coverage: ["node", "runner.mjs", "coverage"],
  start: ["node", "server.mjs"],
  readyPath: "/health",
  smoke,
};

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "qa-api-test-"));
  t.after(() => rmSync(root, { force: true, recursive: true }));
  const scripts = join(root, ".opencode", "scripts");
  mkdirSync(scripts, { recursive: true });
  for (const name of ["qa-api.mjs", "lib-gate-hash.mjs", "qa-viewports.mjs"]) {
    copyFileSync(new URL(name, import.meta.url), join(scripts, name));
  }
  const backend = join(root, "server");
  const statusPath = join(root, ".opencode", "api-status", "server.json");
  mkdirSync(backend);
  const write = (name, content) => writeFileSync(join(backend, name), content);
  write("runner.mjs", `
    import { appendFileSync, writeFileSync } from "node:fs";
    const mode = process.argv[2];
    appendFileSync("runs.txt", mode + "\\n");
    if (mode === "unreadable") {
      console.error(${JSON.stringify(marker)});
    } else {
      console.log("# pass 3\\n# fail 0");
      if (mode !== "test") console.log("# file | line % | branch % | funcs % | uncovered lines\\n# all files | 90 | 90 | 90 |");
    }
    if (mode === "coverage-error") process.exitCode = 7;
    if (mode === "test-error") process.exitCode = 8;
    if (mode === "mutate") writeFileSync("changed.mjs", "export const changed = true;\\n");
  `);
  write("server.mjs", `
    import { createServer } from "node:http";
    createServer(async (req, res) => {
      const path = new URL(req.url, "http://127.0.0.1").pathname;
      let status = 404;
      if (path === "/health") status = 200;
      if (path === "/items") {
        if (req.method === "GET") status = 200;
        if (req.method === "POST") {
          let body = "";
          for await (const chunk of req) body += chunk;
          status = body === "{}" && req.headers["content-type"] === "application/json" ? 400 : 500;
        }
      }
      if (path === "/admin") status = 401;
      if (path === "/redirect") {
        res.setHeader("location", "/items");
        status = 302;
      }
      res.writeHead(status).end();
    }).listen(Number(process.env.PORT), "127.0.0.1");
  `);
  const config = (value) => write("qa-api.config.json", JSON.stringify(value));
  config(defaultConfig);
  const run = (nodeArgs = [], qaArgs = []) => {
    const env = { ...process.env };
    delete env.NODE_TEST_CONTEXT; // A standalone Node runner must emit its normal summary.
    const result = spawnSync(process.execPath, [...nodeArgs, join(scripts, "qa-api.mjs"), ...qaArgs], {
      cwd: root, env, encoding: "utf8", timeout: 15_000,
    });
    assert.ifError(result.error);
    return {
      code: result.status,
      output: result.stdout + result.stderr,
      status: existsSync(statusPath) ? JSON.parse(readFileSync(statusPath, "utf8")) : null,
    };
  };
  const runs = () => readFileSync(join(backend, "runs.txt"), "utf8").trim().split("\n");
  return { backend, statusPath, write, config, run, runs };
}

for (const [label, overrides, statuses] of [
  ["explicit auth", { hasAuth: true, smoke: [...smoke, auth] }, [200, 400, 404, 401]],
  ["explicit no auth", { hasAuth: false }, [200, 400, 404]],
  ["legacy with 401", { smoke: [...smoke, auth] }, [200, 400, 404, 401]],
  ["legacy without 401", {}, [200, 400, 404]],
]) {
  test(`${label} checks the declared HTTP statuses`, (t) => {
    const f = fixture(t);
    f.config({ ...defaultConfig, ...overrides });
    const result = f.run();
    assert.equal(result.code, 0, result.output);
    assert.equal(result.status.ok, true);
    assert.equal(result.status.coverageMin, 70);
    assert.match(result.status.srcHash, /^[a-f\d]{64}$/);
    assert.deepEqual(result.status.smoke.map((entry) => entry.got), statuses);
    assert.deepEqual(f.runs(), ["test", "coverage"]);
  });
}

const invalidConfigs = [
  ["missing smoke", { smoke: undefined }, /smoke must be a nonempty array/],
  ["empty smoke", { smoke: [] }, /smoke must be a nonempty array/],
  ["wrong smoke type", { smoke: {} }, /smoke must be a nonempty array/],
  ["missing base status", { smoke: smoke.slice(0, 2) }, /missing expected status\(es\): 404/],
  ["auth without 401", { hasAuth: true }, /missing expected status\(es\): 401/],
  ["nonboolean auth", { hasAuth: "false" }, /hasAuth must be a boolean/],
  ["null case", { smoke: [null, ...smoke] }, /smoke\[0\] must be an object/],
  ["external path", { smoke: [{ path: "//example.invalid/", expect: 200 }, ...smoke] }, /path must be a local URL path/],
  ["non-numeric status", { smoke: [{ path: "/items", expect: "200" }, ...smoke] }, /expect must be an integer/],
  ["invalid method", { smoke: [{ path: "/items", method: "not a method", expect: 200 }, ...smoke] }, /method must be a supported/],
  ["invalid GET body", { smoke: [{ path: "/items", body: {}, expect: 200 }, ...smoke] }, /body is not allowed/],
  ["empty command", { test: [] }, /test must be a nonempty command array/],
  ["invalid framework", { framework: "constructor" }, /framework must be/],
  ["invalid coverage floor", { coverageMin: -1 }, /coverageMin must be a number/],
];
for (const [label, overrides, diagnostic] of invalidConfigs) {
  test(`invalid config: ${label}`, (t) => {
    const f = fixture(t);
    f.config({ ...defaultConfig, ...overrides });
    const result = f.run();
    assert.equal(result.code, 2, result.output);
    assert.match(result.output, diagnostic);
    assert.equal(result.status.ok, false);
    assert.throws(f.runs, { code: "ENOENT" });
  });
}

test("same resolved test and coverage invocation runs once", (t) => {
  const f = fixture(t);
  f.config({ ...defaultConfig, test: [process.execPath, ...defaultConfig.coverage.slice(1)] });
  const result = f.run();
  assert.equal(result.code, 0, result.output);
  assert.deepEqual(f.runs(), ["coverage"]);
});

test("stock Node coverage also supplies default test evidence", (t) => {
  const f = fixture(t);
  f.write("app.mjs", "export const sum = (a, b) => a + b;\n");
  f.write("app.test.mjs", `
    import test from "node:test";
    import assert from "node:assert/strict";
    import { appendFileSync } from "node:fs";
    import { sum } from "./app.mjs";
    test("sum", () => {
      appendFileSync("runs.txt", "stock\\n");
      assert.equal(sum(2, 3), 5);
    });
  `);
  f.config({ ...defaultConfig, test: undefined, coverage: undefined });
  const result = f.run();
  assert.equal(result.code, 0, result.output);
  assert.deepEqual(f.runs(), ["stock"]);
  assert.equal(result.status.tests.pass, 1);
  assert.equal(result.status.coverage, 100);
});

test("a quiet pytest command retries once and reuses the retry for coverage", (t) => {
  const f = fixture(t);
  f.write("pytest.cjs", `
    const childProcess = require("node:child_process");
    const spawn = childProcess.spawn;
    childProcess.spawn = (cmd, args, options) => {
      if (cmd === "qa-api-fixture-python") {
        return spawn(process.execPath, ["pytest-runner.mjs", String(args.includes("addopts="))], options);
      }
      return spawn(cmd, args, options);
    };
    require("node:module").syncBuiltinESMExports();
  `);
  f.write("pytest-runner.mjs", `
    import { appendFileSync } from "node:fs";
    const fallback = process.argv[2] === "true";
    appendFileSync("runs.txt", (fallback ? "fallback" : "quiet") + "\\n");
    console.log("TOTAL 100 10 90%");
    if (fallback) console.log("3 passed in 0.1s");
  `);
  const command = ["python", "-m", "pytest", "--cov=app"];
  f.config({ ...defaultConfig, framework: "python", python: "qa-api-fixture-python", test: command, coverage: command });
  const result = f.run(["--require", join(f.backend, "pytest.cjs")]);
  assert.equal(result.code, 0, result.output);
  assert.deepEqual(f.runs(), ["quiet", "fallback"]);
  assert.equal(result.status.tests.pass, 3);
  assert.equal(result.status.coverage, 90);
});

for (const [phase, mode, exit] of [["coverage", "coverage-error", 7], ["test", "test-error", 8]]) {
  test(`a ${phase} exit ${exit} fails despite plausible output`, (t) => {
    const f = fixture(t);
    f.config({ ...defaultConfig, [phase]: ["node", "runner.mjs", mode] });
    const result = f.run();
    assert.equal(result.code, 1, result.output);
    assert.equal(result.status.ok, false);
    assert.match(result.output, new RegExp(`FAIL +${phase === "test" ? "tests" : phase}: command exited ${exit}`));
  });
}

test("coverage below the configured floor fails", (t) => {
  const f = fixture(t);
  f.config({ ...defaultConfig, coverageMin: 95 });
  const result = f.run();
  assert.equal(result.code, 1, result.output);
  assert.equal(result.status.coverageMin, 95);
  assert.match(result.output, /FAIL +coverage: 90% line \(min 95%\)/);
});

for (const args of [["--coverage-min", "70"], ["--coverage-min=70"]]) {
  test(`coverage floor is config-only (${args.join(" ")})`, (t) => {
    const f = fixture(t);
    const result = f.run([], args);
    assert.equal(result.code, 2, result.output);
    assert.match(result.output, /set coverageMin in qa-api\.config\.json/);
    assert.equal(result.status.ok, false);
    assert.throws(f.runs, { code: "ENOENT" });
  });
}

test("unreportable coverage fails even with a zero exit", (t) => {
  const f = fixture(t);
  f.config({ ...defaultConfig, coverage: defaultConfig.test });
  const result = f.run();
  assert.equal(result.code, 1, result.output);
  assert.match(result.output, /FAIL +coverage: coverage not reported/);
  assert.deepEqual(f.runs(), ["test"]);
});

const coverageReports = [
  ["Istanbul text", "node", "File | % Stmts | % Branch | % Funcs | % Lines | Uncovered Line #s\nAll files | 98 | 91 | 88 | 45 | 1-3", 45, "line"],
  ["Istanbul text-summary", "node", "Statements : 98% ( 98/100 )\nLines : 68.5% ( 137/200 )", 68.5, "line"],
  ["LLVM text report", "rust", "Filename  Regions  Missed Regions  Cover  Functions  Missed Functions  Executed  Lines  Missed Lines  Cover  Branches  Missed Branches  Cover\nTOTAL  100  1  99.00%  10  1  90.00%  200  101  49.50%  26  2  92.31%", 49.5, "line"],
  ["Go package statement coverage", "go", "ok example/a 0.1s coverage: 98.0% of statements\nok example/b 0.1s coverage: 65.2% of statements", 65.2, "statement"],
  ["statements without a line summary", "node", "Statements : 99% ( 99/100 )\nAll files | 99 | 99 | 99", null, null],
  ["pytest-cov branch aggregate", "python", "Name Stmts Miss Branch BrPart Cover\nTOTAL 100 1 50 0 99%", null, null],
];
for (const [label, framework, report, percent, metric] of coverageReports) {
  test(`${label} does not pass based on an unrelated percentage`, (t) => {
    const f = fixture(t);
    f.write("coverage.mjs", `console.log(${JSON.stringify(report)});`);
    f.config({ ...defaultConfig, framework, coverage: ["node", "coverage.mjs"] });
    const result = f.run();
    assert.equal(result.code, 1, result.output);
    assert.equal(result.status.ok, false);
    assert.equal(result.status.coverage, percent);
    assert.equal(result.status.coverageMetric, metric);
    assert.ok(result.output.includes(percent === null ? "coverage not reported" : `${percent}% ${metric} (min 70%)`));
  });
}

test("a status persistence failure cannot print PASS or leave stale evidence", (t) => {
  const f = fixture(t);
  f.write("fail-status.cjs", `
    const fs = require("node:fs");
    const { basename } = require("node:path");
    const rename = fs.renameSync;
    fs.renameSync = (src, dest) => {
      if (basename(dest) === "server.json") throw new Error(${JSON.stringify(marker)});
      return rename(src, dest);
    };
    require("node:module").syncBuiltinESMExports();
  `);
  assert.equal(f.run().status.ok, true);
  assert.ok(existsSync(f.statusPath));
  const result = f.run(["--require", join(f.backend, "fail-status.cjs")]);
  assert.equal(result.code, 3, result.output);
  assert.equal(result.status, null);
  assert.match(result.output, /INCOMPLETE — could not persist backend status evidence/);
  assert.doesNotMatch(result.output, /qa-api: PASS/);
  assert.ok(!result.output.includes(marker));
  assert.deepEqual(f.runs(), ["test", "coverage", "test", "coverage"]);
});

test("redirects do not satisfy a declared 200 and smoke paths stay private", (t) => {
  const f = fixture(t);
  f.config({ ...defaultConfig, smoke: [{ path: `/redirect?fixture=${marker}`, expect: 200 }, ...smoke.slice(1)] });
  const result = f.run();
  assert.equal(result.code, 1, result.output);
  assert.match(result.output, /smoke\[0\]: got 302, expected 200/);
  assert.ok(!result.output.includes(marker));
  assert.ok(!JSON.stringify(result.status).includes(marker));
});

test("a source change during the run cannot receive passing evidence", (t) => {
  const f = fixture(t);
  f.config({ ...defaultConfig, test: ["node", "runner.mjs", "mutate"] });
  const result = f.run();
  assert.equal(result.code, 3, result.output);
  assert.equal(result.status.ok, false);
  assert.equal(result.status.incomplete, true);
  assert.match(result.status.reason, /inputs changed during verification/);
});

test("secret findings include only safe locations, not matching lines or values", (t) => {
  const f = fixture(t);
  f.write("config.mjs", `export const config = { mode: process.env.MODE, token: "${marker}" };\n`);
  f.write("data.test.mjs", `const token = "${marker}";\n`);
  const result = f.run();
  assert.equal(result.code, 1, result.output);
  assert.deepEqual(result.status.secretFindings, ["config.mjs:1: [redacted]"]);
  assert.ok(!result.output.includes(marker));
  assert.ok(!JSON.stringify(result.status).includes(marker));
});

test("a scan read error is incomplete and its diagnostic is redacted", (t) => {
  const f = fixture(t);
  mkdirSync(join(f.backend, "src"));
  f.write("fail-read.cjs", `
    const fs = require("node:fs");
    const { basename } = require("node:path");
    const original = fs.readdirSync;
    let srcReads = 0;
    fs.readdirSync = (path, ...args) => {
      // Let the initial source snapshot run, then fail the actual scan walk.
      if (basename(path) === "src" && ++srcReads === 2) throw new Error(${JSON.stringify(marker)});
      return original(path, ...args);
    };
    require("node:module").syncBuiltinESMExports();
  `);
  const result = f.run(["--require", join(f.backend, "fail-read.cjs")]);
  assert.equal(result.code, 3, result.output);
  assert.equal(result.status.ok, false);
  assert.match(result.status.reason, /secret scan could not read/);
  assert.ok(!result.output.includes(marker));
  assert.ok(!JSON.stringify(result.status).includes(marker));
});

for (const [label, code, setup, reason] of [
  ["malformed JSON", 2, (f) => f.write("qa-api.config.json", `{"secret":"${marker}",${marker}}`), /could not be read as JSON/],
  ["unreadable runner counts", 3, (f) => f.config({ ...defaultConfig, test: ["node", "runner.mjs", "unreadable"] }), /test pass-count unreadable/],
  ["boot error", 3, (f) => f.write("server.mjs", `console.error(${JSON.stringify(marker)}); process.exitCode = 1;`), /start command exited/],
]) {
  test(`${label} does not expose raw diagnostic text`, (t) => {
    const f = fixture(t);
    setup(f);
    const result = f.run();
    assert.equal(result.code, code, result.output);
    assert.match(result.status.reason, reason);
    assert.ok(!result.output.includes(marker));
    assert.ok(!JSON.stringify(result.status).includes(marker));
  });
}
