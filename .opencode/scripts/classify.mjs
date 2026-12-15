#!/usr/bin/env node
/**
 * classify.mjs — compute the change class (A-E) from the diff, instead of
 * trusting the model to judge it at Phase 3.
 *
 * Why this exists: the SOP defines classes in prose, so a model decides the
 * class by reading prose. Two models decide differently, and an under-declared
 * class silently skips gates while an over-declared class runs browser checks on
 * a one-line fix. This script makes the class a deterministic function of the
 * changed files: same diff, same class, any model.
 *
 * It does NOT replace the model's judgment where judgment is genuinely needed
 * (is this a redesign?). It gives a floor: the class can be RAISED by the model
 * (declare why), never lowered below what the diff forces.
 *
 * Usage:
 *   node .opencode/scripts/classify.mjs                 # staged + unstaged + untracked
 *   node .opencode/scripts/classify.mjs --base HEAD~1   # diff against a ref
 *   node .opencode/scripts/classify.mjs --files a,b,c   # explicit paths
 *   node .opencode/scripts/classify.mjs --json          # machine-readable
 *
 * Output (stdout):
 *   CLASS: <A|B|C|D|E> — <one-line reason>
 *   SURFACES: <all detected path-based surfaces>
 *   GATES: <advisory gate hints across those surfaces>
 *   FILES: <n> changed (<n> UI, <n> logic, <n> docs)
 *
 * Exit: 0 = classified · 2 = cannot classify (git failed / no files).
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");

const argv = process.argv.slice(2);
const jsonOut = argv.includes("--json");
const baseIdx = argv.indexOf("--base");
const base = baseIdx >= 0 ? argv[baseIdx + 1] : null;
const filesIdx = argv.indexOf("--files");
const explicitFiles = filesIdx >= 0 ? (argv[filesIdx + 1] || "").split(",").map((s) => s.trim()).filter(Boolean) : null;

const die = (msg) => {
  console.error(`classify: ${msg}`);
  process.exit(2);
};

function git(args) {
  try {
    return execFileSync("git", args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  } catch {
    die(`git ${args[0]} failed${base ? ` (base ${JSON.stringify(base)})` : ""}`);
  }
}

const nulFields = (output) => output === "" ? [] : output.split("\0").slice(0, -1);
const changed = [];
function collectDiff(args) {
  const fields = nulFields(git(["diff", "--name-status", "-z", "--find-renames", ...args, "--"]));
  for (let i = 0; i < fields.length;) {
    const status = fields[i++][0];
    const path = fields[i++];
    if (status === "R" || status === "C") {
      changed.push({ status, path: fields[i++], ...(status === "R" ? { previousPath: path } : {}) });
    } else {
      changed.push({ status, path });
    }
  }
}

if (baseIdx >= 0 && (!base || base.startsWith("--"))) die("--base requires a ref");
if (explicitFiles) {
  for (const input of explicitFiles) {
    const path = (process.platform === "win32" ? input.replace(/\\/g, "/") : input).replace(/^\.\//, "");
    const tracked = nulFields(git(["--literal-pathspecs", "ls-files", "-z", "--", path])).includes(path);
    changed.push({ status: tracked ? (existsSync(join(root, path)) ? "M" : "D") : "A", path });
  }
} else if (base) {
  const tree = git(["rev-parse", "--verify", "--end-of-options", `${base}^{tree}`]).trim();
  collectDiff([tree]);
} else {
  collectDiff(["--cached"]);
  collectDiff([]);
  for (const path of nulFields(git(["ls-files", "-z", "--others", "--exclude-standard"]))) {
    changed.push({ status: "A", path });
  }
}

// de-dupe by path, keeping the "added" status if any source saw it as new
const byPath = new Map();
for (const c of changed) {
  const prev = byPath.get(c.path);
  if (!prev || (prev.status !== "A" && c.status === "A")) byPath.set(c.path, c);
}
const files = [...byPath.values()];

if (files.length === 0) die(explicitFiles ? "--files requires at least one path" : "no changed files");

// --- buckets ----------------------------------------------------------------
const UI_EXT = new Set([".html", ".css", ".scss", ".sass", ".less", ".jsx", ".tsx", ".vue", ".svelte", ".astro"]);
const LOGIC_EXT = new Set([
  ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".py", ".go", ".rs", ".rb", ".php",
  ".java", ".kt", ".kts", ".swift", ".cs", ".sql", ".graphql", ".gql", ".proto", ".prisma",
]);
const DOC_EXT = new Set([".md", ".mdx", ".txt", ".json", ".jsonc", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".env"]);
const NATIVE_EXT = new Set([".dart"]);

const ext = (p) => {
  const d = p.lastIndexOf(".");
  const slash = p.lastIndexOf("/");
  return d > slash ? p.slice(d).toLowerCase() : "";
};
// shared component / token / layout / theme primitives force D for every screen
const SHARED_RE = /(^|\/)(components|ui|design-system|tokens?|theme|themes|styles?\/tokens|layout|layouts)\//i;

const CONFIG_RE = /(?:^|\/)(?:\.[^/]+rc(?:\.[^/]+)?|[^/]+\.config\.[^/]+|(?:ts|js)config(?:\.[^/]+)?\.json|Dockerfile(?:\.[^/]+)?|\.(?:gitignore|gitattributes|graphifyignore|editorconfig|npmrc|env)(?:\.[^/]+)?)$/i;
const DEPENDENCY_RE = /(?:^|\/)(?:[^/]+\.lock(?:\.json)?|package(?:-lock)?\.json|npm-shrinkwrap\.json|pnpm-lock\.ya?ml|bun\.lockb|pubspec\.ya?ml|go\.(?:mod|sum)|Cargo\.toml|pyproject\.toml|Pipfile|requirements[^/]*\.txt|Gemfile|composer\.json|pom\.xml|(?:build|settings)\.gradle(?:\.kts)?)$/i;
const SCHEMA_RE = /(^|\/)(migrations?|schema|prisma|alembic|db)\/|\.(?:sql|prisma)$/i;
const SERVER_RE = /(^|\/)(?:api|server|backend|handlers?|controllers?)\/|(?:^|\/)qa-api\.config\.json$/i;
const TEST_RE = /\.(?:test|spec)\.[^/]+$|(?:^|\/)(?:__tests__|tests?)\//i;
const NATIVE_PATH_RE = /(?:^|\/)(?:native|mobile|ios|android)(?:\/|\.[^/]+$)/i;
const WEB_PATH_RE = /(?:^|\/)web(?:\/|\.[^/]+$)/i;
const manifestCache = new Map();
function isNativeJsx(path) {
  if (/\.(?:native|ios|android)\.[^/]+$/i.test(path)) return true;
  if (/\.web\.[^/]+$/i.test(path)) return false;
  const nativePath = path.search(NATIVE_PATH_RE);
  const webPath = path.search(WEB_PATH_RE);
  if (nativePath !== webPath) return nativePath > webPath;
  let dir = dirname(join(root, path));
  for (;;) {
    if (!manifestCache.has(dir)) {
      let native = null;
      try {
        const pkg = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
        native = ["dependencies", "devDependencies", "peerDependencies", "optionalDependencies"].some((key) =>
          pkg[key]?.["react-native"] || pkg[key]?.expo
        );
      } catch {
        // Missing or unreadable manifests provide no signal.
      }
      manifestCache.set(dir, native);
    }
    const native = manifestCache.get(dir);
    if (native !== null) return native;
    const parent = dirname(dir);
    if (dir === root || dir === parent) return false;
    dir = parent;
  }
}

// --- per-file classification (a file can force a class) ---------------------
const CLASS_RANK = { A: 0, B: 1, C: 2, D: 3, E: 4 };
const GATES = {
  A: "G0,G2,G8,G9",
  B: "G0,G1,G2,G3,G7,G8,G9",
  C: "G0,G1,G2,G4,G5-fast,G8,G9",
  D: "G0,G1,G2,G3,G4,G5,G6,G7,G8,G9",
  E: "G0,G1,G2,G3,G6b,G7,G8,G9",
};

const reasons = [];
const notes = new Set();
const surfaces = new Set();
const counts = { ui: 0, logic: 0, docs: 0, native: 0, other: 0 };
let classOut = "A";
let headline;
const bump = (cls, why) => {
  if (CLASS_RANK[cls] > CLASS_RANK[classOut]) {
    classOut = cls;
    headline = { cls, why };
  }
  reasons.push({ cls, why });
};

function classifyPath(p, status) {
  const e = ext(p);
  const label = /[\t\r\n\x1b]/.test(p) ? JSON.stringify(p) : p;
  let bucket;
  if (DEPENDENCY_RE.test(p)) {
    bucket = "docs";
    surfaces.add("dependency");
    notes.add(`${label}: manifest/lockfile — verify dependency impact and run the G2 audit when dependencies changed.`);
  } else if (CONFIG_RE.test(p) || [".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env"].includes(e)) {
    bucket = "docs";
    surfaces.add("config");
    notes.add(`${label}: configuration — review runtime, build, CI and security impact before choosing verification.`);
  } else if (TEST_RE.test(p) && (LOGIC_EXT.has(e) || UI_EXT.has(e) || NATIVE_EXT.has(e))) {
    bucket = "logic";
    surfaces.add("logic");
    bump("B", `${label} (test code)`);
  } else if (NATIVE_EXT.has(e) || ((e === ".tsx" || e === ".jsx") && isNativeJsx(p))) {
    bucket = "native";
    surfaces.add("native");
    bump("E", `${label} (native UI signal)`);
  } else if (UI_EXT.has(e)) {
    bucket = "ui";
    surfaces.add("web");
    if (SHARED_RE.test(p)) {
      bump("D", `${label} (shared component/token/layout)`);
    } else if (status === "A" || status === "C") {
      bump("D", `${label} (new UI file)`);
    } else {
      bump("C", `${label} (existing web UI)`);
    }
  } else if (LOGIC_EXT.has(e)) {
    bucket = "logic";
    surfaces.add("logic");
    bump("B", `${label} (logic)`);
  } else if (DOC_EXT.has(e)) {
    bucket = "docs";
    surfaces.add("docs");
  } else {
    bucket = "other";
    surfaces.add("other");
  }

  if (SCHEMA_RE.test(p) || SERVER_RE.test(p) && (bucket === "logic" || CONFIG_RE.test(p)) ||
      /(^|\/)routes?\//i.test(p) && bucket === "logic" && !WEB_PATH_RE.test(p) && !NATIVE_PATH_RE.test(p)) {
    surfaces.add("backend");
    if (SCHEMA_RE.test(p) || bucket === "logic") bump("B", `${label} (server/schema signal)`);
    notes.add(`${label}: backend signal — check G3b scope and qa-api.config.json for the affected backend.`);
  }
  return bucket;
}

for (const { status, path, previousPath } of files) {
  if (previousPath) classifyPath(previousPath, "D");
  counts[classifyPath(path, status)]++;
}

const gateIds = new Set(["G0", "G2", "G8", "G9"]);
for (const { cls } of reasons) GATES[cls].split(",").forEach((gate) => gateIds.add(gate));
if (surfaces.has("backend")) gateIds.add("G3b");
if (gateIds.has("G5")) gateIds.delete("G5-fast");
const gates = [...gateIds].sort().join(",");
const reason = headline?.why ?? (surfaces.has("other") ? "no recognized code/UI class signal; review uncategorized paths" : "only docs/config/dependencies detected");

if (jsonOut) {
  console.log(
    JSON.stringify(
      {
        class: classOut,
        gates,
        advisory: true,
        surfaces: [...surfaces].sort(),
        files: files.length,
        counts,
        reasons: reasons.map((r) => `${r.cls} — ${r.why}`),
        notes: [...notes],
      },
      null,
      2
    )
  );
} else {
  console.log(`CLASS: ${classOut} — ${reason}`);
  console.log(`SURFACES: ${[...surfaces].sort().join(", ")} (advisory; confirm against the diff)`);
  console.log(`GATES: ${gates} (advisory; see QUALITY_GATE.md for applicability)`);
  console.log(
    `FILES: ${files.length} changed (${counts.ui} UI, ${counts.logic} logic, ${counts.docs} docs, ${counts.native} native, ${counts.other} other)`
  );
  for (const r of reasons) if (r !== headline) console.log(`  · ${r.cls} — ${r.why}`);
  for (const n of notes) console.log(`  ! ${n}`);
  if (classOut === "A") console.log("  -> Review config, dependency and unknown-path impact before choosing Fast-path.");
  if (surfaces.has("logic")) console.log("  -> logic: build+typecheck+lint+test; G5 if material web behavior is affected.");
  if (gateIds.has("G5-fast")) console.log("  -> UI tweak: qa-gate render + risk-scoped G5-fast; screenshots only when useful or required.");
  if (gateIds.has("G5")) console.log("  -> new screen/redesign: qa-gate render + G5 per live viewport policy + qa-perf.");
  if (surfaces.has("native")) console.log("  -> native: analyze+test + device/emulator screenshot (G6b). Apply browser gates to affected web surfaces, not native-only work.");
}
process.exit(0);
