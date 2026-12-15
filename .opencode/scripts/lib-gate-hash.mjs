// lib-gate-hash.mjs — shared hash of the lint-relevant (UI) files under some
// roots. qa-gate.mjs writes it into gate-status.json; precommit-gate.mjs
// recomputes it to prove the gate ran on the CURRENT tree (no stale PASS).
// Also used by qa-api.mjs / precommit-gate.mjs for the backend source hash.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { join, relative } from "node:path";
import { loadViewportPolicy } from "./qa-viewports.mjs";

export const UI_EXTS = new Set([".html", ".css", ".jsx", ".tsx", ".vue", ".svelte", ".astro"]);
export const UI_INPUT_EXTS = new Set([...UI_EXTS, ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"]);
const SKIP_DIR = new Set(["node_modules", "dist", "build", "coverage", "graphify-out", "data"]);
export const skipsHashDir = (name) => name.startsWith(".") || SKIP_DIR.has(name);

export function listHashInputs(roots, exts, { strict = false } = {}) {
  const files = [];
  const walk = (p) => {
    let st;
    try { st = statSync(p); } catch (error) {
      // A staged deletion may legitimately leave an evidence target absent.
      if (strict && error.code !== "ENOENT") throw error;
      return;
    }
    if (st.isDirectory()) {
      let ents;
      try { ents = readdirSync(p, { withFileTypes: true }); } catch (error) {
        if (strict) throw error;
        return;
      }
      for (const e of ents) {
        if (e.isDirectory()) {
          if (!skipsHashDir(e.name)) walk(join(p, e.name));
        } else if (e.isFile()) {
          const d = e.name.lastIndexOf(".");
          if (d > 0 && exts.has(e.name.slice(d).toLowerCase())) files.push(join(p, e.name));
        }
      }
    } else if (st.isFile()) {
      const d = p.lastIndexOf(".");
      if (d > 0 && exts.has(p.slice(d).toLowerCase())) files.push(p);
    }
  };
  roots.forEach(walk);
  return files.sort();
}

// Keep the QA writer's hash format unchanged: sorted relative paths and raw bytes.
export function hashWithExts(roots, root, exts, options) {
  const files = listHashInputs(roots, exts, options);
  const h = createHash("sha256");
  for (const f of files) {
    try { h.update(relative(root, f)); h.update("\0"); h.update(readFileSync(f)); h.update("\0"); } catch (error) {
      if (options?.strict) throw error;
    }
  }
  return { hash: h.digest("hex"), files: files.length };
}

export function hashInputs(roots, root, policy = loadViewportPolicy(root), options) {
  const inputs = hashWithExts(roots, root, UI_INPUT_EXTS, options);
  const hash = createHash("sha256").update(inputs.hash).update("\0").update(JSON.stringify(policy)).digest("hex");
  return { ...inputs, hash };
}
