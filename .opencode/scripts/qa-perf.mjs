#!/usr/bin/env node
/**
 * qa-perf.mjs — one command = the mechanical G6 gate (a11y + performance).
 *
 * qa-gate (G4) lints the design floor and screenshots (G5) prove the layout
 * looks right, but neither catches a layout SHIFT or an a11y-tree violation: a
 * screenshot of a page that jumped looks fine. G6 is the only gate that measures
 * that, so this makes it falsifiable in one command, like qa-gate does for G4.
 *
 * Per page it measures:
 *   - CLS   (cumulative layout shift)            pass < 0.1
 *   - LCP   (largest contentful paint, ms)        pass < 2500
 *   - a11y  (axe-core: critical violations)       pass = 0 critical
 *   - console errors / failed requests / 4xx       pass = 0
 *   - horizontal overflow at minimum supported width  pass = none
 *
 * Sweep: point it at a FOLDER and it tests every top-level *.html page (class D
 * "full" = all pages, not one). Point it at a file or --url for one page.
 *
 * SPA / served-asset note: a single-page app whose CSS/JS load from absolute
 * paths (/static/...) needs those assets served at the server root. If the
 * built UI lives in a subfolder (web/, public/), point --asset-root at the
 * folder that maps to "/" so the assets resolve — otherwise the page renders
 * unstyled and every measurement is a false reading:
 *     node .opencode/scripts/qa-perf.mjs web/ --asset-root web
 * (--asset-root defaults to the page's own folder, which is right for a plain
 * site; only set it when the app is served from a different root than its pages.)
 *
 * axe-core is VENDORED at scripts/vendor/axe.min.js, so a11y runs offline. Only
 * if that file is missing AND the CDN is unreachable does a11y report INCOMPLETE
 * (exit 3) — never a silent PASS. Missing Chrome/puppeteer is also exit 3.
 *
 * Usage:
 *   node .opencode/scripts/qa-perf.mjs --url http://localhost:3000/
 *   node .opencode/scripts/qa-perf.mjs dist/index.html       (one page)
 *   node .opencode/scripts/qa-perf.mjs dist/                 (sweep every *.html)
 *   node .opencode/scripts/qa-perf.mjs web/ --asset-root web  (SPA served from web/)
 *   flags: --lcp 2500 --cls 0.1 --axe <url-or-path> --asset-root <dir>
 *          --artifact-id <id> (or QA_ARTIFACT_ID; unset for unbound measurements)
 *
 * Exit: 0 pass · 1 a threshold failed · 2 cannot run · 3 measurement incomplete.
 */
import { createServer } from "node:http";
import { readFile, stat, readdir, realpath } from "node:fs/promises";
import { existsSync, writeFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { parseArgs } from "node:util";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join, resolve, relative, extname, normalize, sep } from "node:path";
import { loadViewportPolicy } from "./qa-viewports.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const statusPath = join(root, ".opencode", "perf-status.json");
const localAxe = join(here, "vendor", "axe.min.js");

function writeStatus(artifactId, result) {
  mkdirSync(dirname(statusPath), { recursive: true });
  writeFileSync(statusPath, JSON.stringify({
    tool: "qa-perf", v: 4, at: new Date().toISOString(),
    ...(artifactId ? { artifactId } : {}), ...result,
  }, null, 2) + "\n");
}

export function readOptions(args, env = process.env) {
  const { values, positionals } = parseArgs({
    args, allowPositionals: true,
    options: Object.fromEntries(["url", "lcp", "cls", "axe", "asset-root", "artifact-id"].map((name) => [name, { type: "string" }])),
  });
  if (positionals.length !== (values.url !== undefined ? 0 : 1)) {
    throw new Error("give exactly one --url, file, or folder (e.g. qa-perf.mjs dist/)");
  }
  if (values.url !== undefined && !["http:", "https:"].includes(new URL(values.url).protocol)) {
    throw new Error("--url must be an HTTP(S) URL");
  }
  const lcp = Number(values.lcp ?? "2500"), cls = Number(values.cls ?? "0.1");
  if (![lcp, cls].every((n) => Number.isFinite(n) && n > 0)) throw new Error("--lcp and --cls must be positive finite numbers");
  return {
    lcp, cls, url: values.url, target: positionals[0], assetRoot: values["asset-root"],
    artifactId: (values["artifact-id"] ?? env.QA_ARTIFACT_ID)?.trim() || undefined,
    axe: values.axe ?? (existsSync(localAxe) ? localAxe : "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"),
  };
}

// --- resolve puppeteer-core + Chrome (same dependency qa-gate uses) --------
function loadPuppeteer() {
  const candidates = [];
  if (process.env.APPDATA) candidates.push(join(process.env.APPDATA, "npm", "node_modules", "puppeteer-core"));
  // NODE_PATH also works for createRequire, e.g. NODE_PATH=$(npm root -g) in CI.
  for (const c of candidates) { try { return require(c); } catch { /* next */ } }
  try { return require("puppeteer-core"); } catch { /* next */ }
  return null;
}
function findChrome() {
  if (process.env.CHROME_PATH && existsSync(process.env.CHROME_PATH)) return process.env.CHROME_PATH;
  const g = [
    process.env.LOCALAPPDATA && join(process.env.LOCALAPPDATA, "Google/Chrome/Application/chrome.exe"),
    process.env.PROGRAMFILES && join(process.env.PROGRAMFILES, "Google/Chrome/Application/chrome.exe"),
    process.env["PROGRAMFILES(X86)"] && join(process.env["PROGRAMFILES(X86)"], "Google/Chrome/Application/chrome.exe"),
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ].filter(Boolean);
  return g.find((p) => existsSync(p)) || null;
}

// --- optional zero-dep static server for a file/folder target --------------
// rootDir maps to "/" (so absolute asset paths resolve); pageDir is where the
// SPA's index.html lives, used as the fallback for unknown paths.
const MIME = { ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".ico": "image/x-icon", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8" };
async function startStaticServer(rootDir, pageDir) {
  rootDir = await realpath(rootDir);
  const server = createServer(async (req, res) => {
    try {
      const urlPath = decodeURIComponent((req.url || "/").split("?")[0]);
      let rel = urlPath === "/" ? "index.html" : urlPath.replace(/^\/+/, "");
      let full = normalize(join(rootDir, rel));
      if (!full.startsWith(rootDir + sep) && full !== rootDir) { res.writeHead(403); res.end("Forbidden"); return; }
      let info = await stat(full).catch(() => null);
      if (info && info.isDirectory()) { full = join(full, "index.html"); info = await stat(full).catch(() => null); }
      if (!info && !extname(rel) && req.headers.accept?.includes("text/html")) {
        // Fall back for navigation only. A missing asset must remain a 404.
        const index = join(pageDir, "index.html");
        const idxInfo = await stat(index).catch(() => null);
        if (idxInfo && idxInfo.isFile()) { full = index; info = idxInfo; }
      }
      if (!info?.isFile()) { res.writeHead(404); res.end("404"); return; }
      full = await realpath(full);
      const actual = relative(rootDir, full);
      if (actual === ".." || actual.startsWith(`..${sep}`) || resolve(rootDir, actual) !== full) { res.writeHead(403); res.end("Forbidden"); return; }
      const data = await readFile(full);
      res.writeHead(200, { "Content-Type": MIME[extname(full).toLowerCase()] || "application/octet-stream", "Cache-Control": "no-cache" });
      res.end(data);
    } catch (e) { res.writeHead(500); res.end("500 " + e.message); }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const port = server.address().port;
  return { server, url: `http://127.0.0.1:${port}/` };
}

// This function runs in the browser, with no Node scope.
export function observeMetrics() {
  const metrics = window.__perf = { lcp: null, cls: null, shifts: [], supported: {} };
  function observe(type, record) {
    try {
      if (!globalThis.PerformanceObserver?.supportedEntryTypes?.includes(type)) return false;
      new PerformanceObserver((list) => list.getEntries().forEach(record)).observe({ type, buffered: true });
      return true;
    } catch { return false; }
  }
  metrics.supported.lcp = observe("largest-contentful-paint", (e) => { metrics.lcp = e.startTime; });
  metrics.supported.cls = observe("layout-shift", (e) => {
    if (e.hadRecentInput) return;
    metrics.cls += e.value;
    metrics.shifts.push({ v: Math.round(e.value * 1000) / 1000, t: Math.round(e.startTime), src: (e.sources || []).map((s) => s.node ? (s.node.nodeName + (s.node.className ? "." + String(s.node.className).split(" ")[0] : "")) : "?").slice(0, 3) });
  });
  if (metrics.supported.cls) metrics.cls = 0;
}

// --- one page --------------------------------------------------------------
async function measurePage(browser, url, overflowWidth, axe) {
  const page = await browser.newPage();
  const consoleErrors = [], failed = [], httpErr = [];
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text().slice(0, 200)); });
  page.on("pageerror", (e) => consoleErrors.push("PAGEERROR " + String(e).slice(0, 200)));
  page.on("requestfailed", (r) => failed.push(r.url()));
  page.on("response", (r) => { if (r.status() >= 400) httpErr.push(r.status() + " " + r.url()); });

  await page.evaluateOnNewDocument(observeMetrics);

  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(url, { waitUntil: "networkidle0", timeout: 45000 });
  await new Promise((r) => setTimeout(r, 1800)); // let LCP settle and late shifts land

  const perf = await page.evaluate(() => window.__perf);

  // Unavailable axe is INCOMPLETE, not a threshold failure.
  let a11y;
  try {
    await page.addScriptTag(/^https?:\/\//i.test(axe) ? { url: axe } : { path: axe });
    a11y = await page.evaluate(async () => {
      const r = await window.axe.run(document, { resultTypes: ["violations"] });
      const by = (imp) => r.violations.filter((v) => v.impact === imp).length;
      return { ok: true, critical: by("critical"), serious: by("serious"), total: r.violations.length, ids: r.violations.map((v) => v.id + "(" + v.impact + ")").slice(0, 12) };
    });
  } catch (e) { a11y = { ok: false, note: "axe-core unavailable: " + String(e).slice(0, 120) }; }

  await page.setViewport({ width: overflowWidth, height: 800 });
  await page.reload({ waitUntil: "networkidle0", timeout: 45000 });
  await new Promise((r) => setTimeout(r, 400));
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);

  await page.close();
  return { perf, a11y, consoleErrors, failed, httpErr, overflow };
}

export function checksFor(r, options, overflowWidth) {
  const checks = [];
  const push = (name, pass, detail) => checks.push({ name, pass, detail, ...(pass === null ? { incomplete: true } : {}) });
  const metric = (name, limit, unit) => {
    const value = r.perf?.[name];
    const supported = r.perf?.supported?.[name];
    const measured = supported && Number.isFinite(value) && (name === "lcp" ? value > 0 : value >= 0);
    push(name.toUpperCase(), measured ? value < limit : null, measured
      ? `${value}${unit} (max ${limit})` : supported ? "no metric recorded" : "observer unavailable");
  };
  metric("lcp", options.lcp, "ms");
  metric("cls", options.cls, "");
  push("a11y critical", r.a11y.ok ? r.a11y.critical === 0 : null, r.a11y.ok ? `${r.a11y.critical} critical, ${r.a11y.serious} serious` : r.a11y.note);
  push("console errors", r.consoleErrors.length === 0, `${r.consoleErrors.length}`);
  push("network (failed/HTTP errors)", r.failed.length + r.httpErr.length === 0, `${r.failed.length} failed, ${r.httpErr.length} HTTP errors`);
  push(`overflow @${overflowWidth}`, r.overflow === false, r.overflow ? "horizontal scroll present" : "none");
  return checks;
}

async function main(args) {
  let options, server, browser, viewportPolicy, pages;
  let started = false;
  const results = [];
  const record = (result) => writeStatus(options?.artifactId ?? (!options ? process.env.QA_ARTIFACT_ID?.trim() : undefined), {
    ...(viewportPolicy ? { viewportPolicy } : {}), pageCount: results.length, pages: results, ...result,
  });
  try {
    options = readOptions(args);
    viewportPolicy = loadViewportPolicy(root);
    const overflowWidth = viewportPolicy.minWidth;
    if (options.url) {
      pages = [{ label: options.url, url: options.url }];
    } else {
      const target = resolve(root, options.target);
      const info = await stat(target);
      const base = info.isDirectory() ? target : dirname(target);
      const assetRoot = options.assetRoot ? resolve(root, options.assetRoot) : base;
      const rel = relative(assetRoot, base);
      if (rel === ".." || rel.startsWith(`..${sep}`) || resolve(assetRoot, rel) !== base) {
        throw new Error("--asset-root must contain the page target");
      }
      const files = info.isDirectory()
        ? (await readdir(target, { withFileTypes: true })).filter((f) => f.isFile() && /\.html$/i.test(f.name)).map((f) => f.name).sort()
        : [relative(base, target)];
      if (!files.length) throw new Error(`no .html pages in ${target}`);
      const s = await startStaticServer(assetRoot, base);
      server = s.server;
      pages = files.map((label) => ({ label, url: s.url + relative(assetRoot, join(base, label)).split(sep).map(encodeURIComponent).join("/") }));
    }

    started = true;
    const puppeteer = loadPuppeteer();
    if (!puppeteer) throw new Error("puppeteer-core not found (install it or set NODE_PATH to npm root -g)");
    const chrome = findChrome();
    if (!chrome) throw new Error("no Chrome/Chromium found (set CHROME_PATH)");
    const axe = options.axe === localAxe ? "vendored" : /^https?:\/\//i.test(options.axe) ? "cdn" : "custom";
    console.log(`qa-perf: ${pages.length} page(s) (LCP<${options.lcp}ms, CLS<${options.cls}, a11y 0 critical); axe: ${axe}`);
    browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });

    for (const pg of pages) {
      try {
        const r = await measurePage(browser, pg.url, overflowWidth, options.axe);
        results.push({ ...pg, lcp: r.perf?.lcp ?? null, cls: r.perf?.cls ?? null, shifts: r.perf?.shifts.slice(0, 5) ?? [],
          a11y: r.a11y, consoleErrors: r.consoleErrors, failedRequests: r.failed, httpErrors: r.httpErr,
          overflow: r.overflow, ...(overflowWidth === 320 ? { overflow320: r.overflow } : {}),
          checks: checksFor(r, options, overflowWidth),
        });
      } catch (error) {
        results.push({ ...pg, checks: [{ name: "page measurement", pass: null, incomplete: true, detail: String(error).slice(0, 160) }] });
      }
    }
    const checks = results.flatMap((p) => p.checks);
    const label = (pass) => pass === null ? "INCOMPLETE" : pass ? "PASS" : "FAIL";
    const incomplete = checks.some((c) => c.incomplete);
    const ok = checks.every((c) => c.pass);
    for (const p of results) {
      console.log(`  ${label(p.checks.some((c) => c.incomplete) ? null : p.checks.every((c) => c.pass))}  ${p.label}`);
      for (const c of p.checks) console.log(`        ${label(c.pass)} ${c.name}: ${c.detail}`);
      for (const s of p.shifts ?? []) console.log(`        shift +${s.v} at ${s.t}ms src: ${s.src.join(", ")}`);
    }
    record({ ok, incomplete, thresholds: { lcp: options.lcp, cls: options.cls }, axe });
    console.log(`qa-perf: ${label(incomplete ? null : ok)} (${results.length} page(s)) -> ${statusPath}`);
    return incomplete ? 3 : ok ? 0 : 1;
  } catch (error) {
    const reason = error.message;
    console.error(`qa-perf: ${started ? "INCOMPLETE — " : ""}${reason}`);
    try { record({ ok: false, incomplete: true, reason }); }
    catch (statusError) { console.error(`qa-perf: cannot write status: ${statusError.message}`); }
    return started ? 3 : 2;
  } finally {
    try { await browser?.close(); }
    finally { server?.close(); }
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  process.exitCode = await main(process.argv.slice(2));
}
