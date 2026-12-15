#!/usr/bin/env node
/**
 * eval-consistency.mjs — deterministic self-eval of the template's own
 * consistency. Turns "trust me, it's wired" into a pass/fail a machine checks.
 *
 * It exists because the recurring failure mode is DRIFT: a command or tool
 * changes in one file while another file still points at the old one (e.g. the
 * design gate became `qa-gate` but an agent profile still said raw `sloplint`).
 * That gap is silent and human-grep misses it. This catches it.
 *
 * Scope: the DETERMINISTIC half of the eval. "Does an agent comply / do
 * outcomes improve" is the empirical half and needs real task runs; this script
 * cannot fabricate those numbers and does not try.
 *
 * Exit 0 = consistent; 1 = drift found (each finding names file:line).
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve, relative } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..");
const findings = [];
const rel = (p) => relative(root, p).replace(/\\/g, "/");

// --- 1. Required artifacts exist -------------------------------------------
const REQUIRED = [
  "AGENTS.md",
  ".opencode/scripts/qa-gate.mjs",
  ".opencode/scripts/lib-gate-hash.mjs",
  ".opencode/scripts/precommit-gate.mjs",
  ".opencode/scripts/install-git-hooks.ps1",
  ".opencode/scripts/qa-perf.mjs",
  ".opencode/scripts/qa-api.mjs",
  ".opencode/scripts/classify.mjs",
  ".opencode/scripts/preflight.mjs",
  ".opencode/scripts/verify-mode.mjs",
  ".opencode/scripts/handoff.mjs",
  ".opencode/scripts/vendor/axe.min.js",
  ".opencode/sops/stacks/_backend.md",
  ".opencode/plugins/qa-gate-guard.js",
  ".opencode/ci/qa-gate.yml",
  ".opencode/sops/QUALITY_GATE.md",
  ".opencode/sops/SUBAGENT_BRIEF.md",
  ".opencode/agents/explore.md",
  ".opencode/commands/ui-audit.md",
  ".opencode/commands/new-feature.md",
];
for (const f of REQUIRED) if (!existsSync(join(root, f))) findings.push(`missing artifact: ${f}`);

// --- 2. Every "done" surface names qa-gate ---------------------------------
const SURFACES = [
  "AGENTS.md",
  ".opencode/commands/ship.md",
  ".opencode/commands/build-ui.md",
  ".opencode/sops/QUALITY_GATE.md",
  ".opencode/sops/DEVELOPMENT.md",
  ".opencode/agents/develop.md",
  ".opencode/agents/ui-designer.md",
  ".opencode/sops/DESIGN_LAW.md",
];
for (const f of SURFACES) {
  const p = join(root, f);
  if (!existsSync(p)) continue;
  if (!readFileSync(p, "utf8").includes("qa-gate")) {
    findings.push(`${f} does not mention qa-gate (drift: design-gate command diverged)`);
  }
}

// --- 3. No instruction surface tells you to RUN raw sloplint as the step ---
// Drift is a copy-pasteable command, not a mention. A doc may explain that
// qa-gate wraps `sloplint --render`; it may not hand the agent a bare command to
// run instead. So: only fenced blocks/inline imperatives whose command starts
// with a runner and never mention qa-gate are flagged. Skill internals (they own
// the linter), troubleshooting, stack notes and the audit-only command are exempt.
const CMD_START = /^\s*(?:\$|>|PS>)?\s*(?:rtk\s+|sudo\s+)?(?:node|npx|npm|pnpm|yarn|sloplint)\b/;
const EXEMPT = [/skills\/hallmark/, /TROUBLESHOOTING/, /\/stacks\//, /bootstrap-windows/, /check-setup/];
const files = ["AGENTS.md", "README.md", "SETUP.md"];
for (const d of ["sops", "agents", "commands"]) {
  const dir = join(root, ".opencode", d);
  if (existsSync(dir)) for (const e of readdirSync(dir, { withFileTypes: true })) if (e.isFile() && e.name.endsWith(".md")) files.push(`.opencode/${d}/${e.name}`);
}
const rawSloplintInvocation = (block) =>
  block.split("\n").some((l) => CMD_START.test(l) && /sloplint/.test(l));
for (const f of files) {
  const p = join(root, f);
  if (!existsSync(p) || EXEMPT.some((re) => re.test(rel(p)))) continue;
  const lines = readFileSync(p, "utf8").split("\n");
  let block = null;
  let blockStart = 0;
  lines.forEach((l, i) => {
    if (/^\s*```/.test(l)) {
      if (block === null) { block = []; blockStart = i; return; }
      const body = block.join("\n");
      const hasQaGate = /qa-gate/.test(body);
      if (!hasQaGate && rawSloplintInvocation(body)) {
        const bad = block.find((b) => CMD_START.test(b) && /sloplint/.test(b)) || "";
        findings.push(`${rel(p)}:${blockStart + 1} fenced command runs raw sloplint instead of qa-gate: ${bad.trim().slice(0, 70)}`);
      }
      block = null;
      return;
    }
    if (block !== null) { block.push(l); return; }
    if (/^\s*[-*]?\s*(?:Run|Then run|Re-run)\b[^\n]*sloplint/.test(l) && !/qa-gate/.test(l)) {
      findings.push(`${rel(p)}:${i + 1} imperatively runs raw sloplint (route it through qa-gate): ${l.trim().slice(0, 70)}`);
    }
  });
}

// --- 4. Prose step drift: a verification step that names sloplint but never
// qa-gate. The fenced/imperative check above misses wrapped prose like
// "…plus sloplint and screenshots". Explanations ("qa-gate runs sloplint"), the
// skill internals, the audit-only command, troubleshooting, stacks and
// DESIGN_LAW (which owns the linter) are exempt. qa-gate counts if it appears on
// the same line OR either neighbour, since prose wraps mid-sentence.
const PROSE_STEP = /sloplint/i;
const PAIRS_STEP = /screenshot|plus sloplint|sloplint and|run sloplint|sloplint to verify/i;
const EXPLAINS = /wraps|runs `?sloplint|to debug|directly only|Layer 1|static tier/i;
const PROSE_EXEMPT = [/DESIGN_LAW/, /skills\/hallmark/, /TROUBLESHOOTING/, /\/stacks\//];
for (const f of files) {
  const p = join(root, f);
  if (!existsSync(p) || PROSE_EXEMPT.some((re) => re.test(rel(p)))) continue;
  const lines = readFileSync(p, "utf8").split("\n");
  lines.forEach((l, i) => {
    if (!PROSE_STEP.test(l) || !PAIRS_STEP.test(l) || EXPLAINS.test(l)) return;
    // Only instruction lines drift. Table rows, frontmatter, and explanatory
    // "N/A / does not apply" prose legitimately mention sloplint + screenshots.
    if (!/^\s*(?:[-*]|\d+\.)\s/.test(l)) return;
    if (/\|/.test(l)) return;
    if (/N\/A|do(?:es)? not apply|assume a browser|not apply/i.test(l)) return;
    const window = [lines[i - 1] ?? "", l, lines[i + 1] ?? ""].join("\n");
    if (/qa-gate/.test(window)) return;
    findings.push(`${rel(p)}:${i + 1} prose step routes verification to sloplint without qa-gate: ${l.trim().slice(0, 70)}`);
  });
}

// --- 5. Backend config is mandated, not optional ---------------------------
// The recurring slip: someone softens "create qa-api.config.json" back to "if it
// exists", which silently removes the backend gate's trigger. In the files that
// must MANDATE it, the obligation has to sit next to the mention, and the
// opt-in phrasing is forbidden. (Stack run-lines may say "declares".)
const mandateFiles = ["AGENTS.md", ".opencode/sops/DEVELOPMENT.md", ".opencode/sops/QUALITY_GATE.md"];
const OPT_IN = /\bif\s+(?:the\s+)?backend\s+declares\b/i;
const MANDATE = /(create|creates|creating|must|required|mandatory|not done without|in the same change|build output|part of the change)/i;
for (const f of mandateFiles) {
  const p = join(root, f);
  if (!existsSync(p)) continue;
  const txt = readFileSync(p, "utf8");
  if (!/qa-api\.config\.json/.test(txt)) {
    findings.push(`${f} no longer mentions qa-api.config.json (backend config mandate dropped)`);
    continue;
  }
  if (OPT_IN.test(txt)) {
    findings.push(`${f} phrases the backend config as opt-in ("if the backend declares") — it must be a create/must rule`);
  }
  const lines = txt.split("\n");
  const near = lines.some((l, i) =>
    /qa-api\.config\.json/.test(l) && MANDATE.test([lines[i - 1] ?? "", l, lines[i + 1] ?? ""].join(" "))
  );
  if (!near) findings.push(`${f} mentions qa-api.config.json but with no create/must rule beside it (became optional)`);
}
// _backend.md must keep the "Required build output" heading so the starter reads as mandatory.
{
  const p = join(root, ".opencode/sops/stacks/_backend.md");
  if (existsSync(p) && !/Required build output/i.test(readFileSync(p, "utf8"))) {
    findings.push(".opencode/sops/stacks/_backend.md lost its 'Required build output' section (config became optional)");
  }
}

// --- 6. Cross-file contracts stay aligned ----------------------------------
const mustContain = (file, pattern, message) => {
  const p = join(root, file);
  if (!existsSync(p) || !pattern.test(readFileSync(p, "utf8"))) findings.push(`${file}: ${message}`);
};
const mustNotContain = (file, pattern, message) => {
  const p = join(root, file);
  if (existsSync(p) && pattern.test(readFileSync(p, "utf8"))) findings.push(`${file}: ${message}`);
};

mustContain(".opencode/sops/DEVELOPMENT.md", /classify\.mjs` must print `CLASS: A/, "Fast-path must verify the class with classify.mjs before starting");
mustNotContain(".opencode/sops/DEVELOPMENT.md", /Gate 7 waived/, "G7 is N/A for Class A, never waived");
mustContain(".opencode/commands/ui-audit.md", /node \.opencode\/scripts\/qa-gate\.mjs/, "UI audit must route through qa-gate");
mustNotContain(".opencode/commands/ui-audit.md", /node \.opencode\/skills\/hallmark\/scripts\/sloplint\.mjs/, "UI audit must not run raw sloplint");
mustContain(".opencode/commands/new-feature.md", /Native class E uses G6b instead/, "new-feature must preserve the native Class-E exception");

const backend = join(root, ".opencode/sops/stacks/_backend.md");
if (existsSync(backend)) {
  const txt = readFileSync(backend, "utf8");
  const blocks = [...txt.matchAll(/```json\s*([\s\S]*?)```/g)].map((m) => m[1]);
  if (blocks.length < 2) findings.push(".opencode/sops/stacks/_backend.md: Node and Python starter JSON blocks are required");
  blocks.slice(0, 2).forEach((b, i) => {
    for (const code of [200, 400, 404, 401]) if (!new RegExp(`\\"expect\\"\\s*:\\s*${code}`).test(b)) {
      findings.push(`.opencode/sops/stacks/_backend.md: ${i === 0 ? "Node" : "Python"} starter missing ${code} smoke`);
    }
  });
  if (/Forward-only is\s+fine/.test(txt)) findings.push(".opencode/sops/stacks/_backend.md: forward-only migration lacks a rollback-plan requirement");
}

mustContain(".opencode/ci/qa-gate.yml", /G2_ALLOW_EMPTY:\s*"false"/, "CI G2 must fail closed by default");
mustNotContain(".opencode/ci/qa-gate.yml", /npm install --no-save/, "CI dependency installs must not use --no-save");
mustNotContain(".opencode/ci/qa-gate.yml", /QA_API_DIR:\s*server/, "CI must discover every backend, not assume server/");
mustContain(".opencode/scripts/check-template.ps1", /'explore'/, "template checker must verify the explore agent loads");
mustContain(".opencode/scripts/check-template.ps1", /SUBAGENT_BRIEF\.md/, "template checker must require SUBAGENT_BRIEF.md");
mustContain(".opencode/scripts/check-template.ps1", /no-write idempotent/, "template checker must exercise installer idempotence");
mustContain(".opencode/sops/stacks/_template.md", /\.opencode\/verify-mode/, "stack template must point verify mode at .opencode/verify-mode");
mustNotContain(".opencode/sops/stacks/_template.md", /Verify mode:\s*<auto\|ask\|off>/, "verify mode must not live inside STACK.md (stack re-detect would wipe it)");
mustContain(".opencode/sops/DEVELOPMENT.md", /\.opencode\/verify-mode/, "verify mode state file must be named in DEVELOPMENT.md");
mustNotContain(".opencode/sops/DEVELOPMENT.md", /Persist the choice in `\.opencode\/STACK\.md`/, "verify mode must not be persisted in STACK.md");
mustNotContain(".opencode/sops/QUALITY_GATE.md", /A handoff with `VERIFY: DEFERRED` or `WAIVED` is not Done/, "WAIVED (user-accepted) and DEFERRED (postponed) must stay distinct, not both 'not Done'");
mustContain(".opencode/sops/CONTEXT.md", /known single file/i, "CONTEXT must exempt a known single file from graphify-first (Fast-path)");
mustNotContain(".opencode/sops/DEVELOPMENT.md", /\(phases 0a-7\)/, "phase heading must read 0-7, not 0a-7 (drift vs agents/AGENTS)");
mustNotContain(".opencode/sops/QUALITY_GATE.md", /Ask the user first\.\*\* Screenshots/, "Gate 5 must reuse the Phase 4 checkpoint, not ask a second time");
mustNotContain(".opencode/sops/DEVELOPMENT.md", /\*\*Ask the user before the browser pass/, "Phase 6 must reuse the Phase 4 checkpoint, not ask a second time");
mustNotContain(".opencode/sops/DESIGN_LAW.md", /Ask the user before the browser pass/, "DESIGN_LAW must reuse the Phase 4 checkpoint, not ask a second time");
mustNotContain(".opencode/commands/build-ui.md", /Ask the user before the browser pass/, "build-ui must reuse the Phase 4 checkpoint, not ask a second time");
mustNotContain("AGENTS.md", /ask before the browser pass/, "AGENTS.md must reuse the Phase 4 checkpoint, not ask a second time");
mustContain(".opencode/commands/ship.md", /selects \*\*full\*\* verification for this run, regardless of the stored/, "ship must run full verification regardless of the saved mode");
mustNotContain(".opencode/commands/ship.md", /Ask the user first|ask once/i, "ship must not add another verify prompt");
mustContain(".opencode/commands/ship.md", /VERIFY:\s*</, "ship handoff must include the VERIFY status line (Gate 8)");
mustNotContain(".opencode/agents/ui-designer.md", /then screenshots, then a11y/, "ui-designer must not run Phase 5/6 (primary owns browser verification)");
mustContain(".opencode/agents/reviewer.md", /rtk go test\*/, "reviewer must be able to verify a Go stack");
mustContain(".opencode/agents/reviewer.md", /rtk cargo test\*/, "reviewer must be able to verify a Rust stack");
mustContain(".opencode/agents/reviewer.md", /rtk flutter test\*/, "reviewer must be able to verify a Flutter stack");
mustContain(".opencode/sops/CONTEXT.md", /read-only subagents[\s\S]*write: deny/i, "CONTEXT must state read-only subagents cannot write artifacts");
mustContain("AGENTS.md", /G0-G9/, "AGENTS.md must point at the full G0-G9 gate set (never enumerate a partial set)");
mustContain(".opencode/sops/DEVELOPMENT.md", /classify\.mjs/, "Phase 3 must compute the class via classify.mjs (not guess it)");
mustContain(".opencode/sops/DEVELOPMENT.md", /preflight\.mjs/, "Phase 1 must run preflight.mjs for the GRAPH token");
mustContain(".opencode/sops/DEVELOPMENT.md", /handoff\.mjs/, "Phase 7 must validate the handoff via handoff.mjs");
mustContain(".opencode/sops/QUALITY_GATE.md", /DELEGATION:/, "Gate 8 must require the DELEGATION token");
mustContain(".opencode/sops/QUALITY_GATE.md", /GRAPH:/, "Gate 8 must require the GRAPH token");
mustContain(".opencode/commands/ship.md", /classify\.mjs/, "ship must compute the class via classify.mjs");
mustContain(".opencode/agents/develop.md", /classify\.mjs/, "develop working-style must route class through classify.mjs");
mustNotContain(".opencode/sops/DEVELOPMENT.md", /Declare: `Fast-path Class A/, "Fast-path class must come from classify.mjs, not a hand-typed declaration");
mustContain(".opencode/commands/build-ui.md", /verify checkpoint/, "build-ui must route Phase 4 into the verify checkpoint");
mustContain(".opencode/ci/qa-gate.yml", /Declared backend[^\n]*missing qa-api\.config\.json/, "CI must fail when a declared backend lacks qa-api.config.json");
mustContain(".opencode/ci/qa-gate.yml", /sop-consistency:/, "installed project CI must run SOP consistency checks");
mustNotContain(".opencode/ci/qa-gate.yml", /check-template\.ps1/, "copied project workflow must not run the template-only checker");
mustContain(".opencode/scripts/eval-score.mjs", /id: "T5"/, "eval scorer must cover the class-E task");
mustContain(".opencode/scripts/eval-score.mjs", /classEHonesty/, "eval scorer must enforce class-E honesty");
mustContain(".opencode/scripts/eval-score.mjs", /const RUNS = 3/, "eval scorer must keep 3 runs per task per arm");
mustContain(".opencode/scripts/eval-score.mjs", /qaGatePass/, "eval scorer must require a real qa-gate PASS flag");
mustContain(".opencode/sops/EVAL.md", /n = 15 per arm/, "eval protocol must state the n=15 per-arm trial count");
mustContain(".opencode/sops/stacks/go.md", /qa-api\.config\.json/, "Go backend stack must route through qa-api");
mustContain(".opencode/sops/stacks/rust.md", /qa-api\.config\.json/, "Rust backend stack must route through qa-api");
mustContain(".opencode/scripts/qa-api.mjs", /statusKey[\s\S]*api-status/, "qa-api must write one status file per backend");
mustContain(".opencode/scripts/qa-api.mjs", /go:\s*\["go", "test"/, "qa-api must support Go as a backend framework");
mustContain(".opencode/scripts/qa-api.mjs", /rust:\s*\["cargo", "test"\]/, "qa-api must support Rust as a backend framework");
mustContain(".opencode/scripts/precommit-gate.mjs", /BACKEND_EXTS[^\n]*["']\.py["'][^\n]*["']\.go["'][^\n]*["']\.rs["']/, "precommit backend gate must detect Python, Go, and Rust source");
mustContain(".opencode/scripts/install-opencode-config.ps1", /action = 'ctx_\*'; resource = '\*'/, "installer must write a complete V2 ctx_* rule");
mustContain(".opencode/ci/qa-gate.yml", /git ls-files[^\n]*'(?:(?:\:\(glob\)\*\*\/)|\*)package\.json'/, "CI backend detection must cover nested package.json files");
mustNotContain(".opencode/sops/CONTEXT.md", /schema rejects that action/, "CONTEXT must not claim ctx_* is invalid in V2");
if (existsSync(join(root, ".opencode", "global-skills"))) {
  mustContain(".github/workflows/template-self-check.yml", /check-template\.ps1/, "template repo must run its own self-check in CI");
}

for (const dir of ["agents", "commands"]) {
  const d = join(root, ".opencode", dir);
  if (!existsSync(d)) continue;
  for (const e of readdirSync(d)) {
    if (!e.endsWith(".md")) continue;
    const txt = readFileSync(join(d, e), "utf8");
    const fm = txt.split("---")[1] ?? "";
    if (/^permission:/m.test(fm) && /^permissions:/m.test(fm)) {
      findings.push(`.opencode/${dir}/${e}: mixes V1 permission with V2 permissions (V1 fields are ignored)`);
    }
    if (dir === "agents" && /^temperature:/m.test(fm) && /^permissions:/m.test(fm)) {
      findings.push(`.opencode/${dir}/${e}: temperature is V1-only and ignored in a V2 agent file`);
    }
    if (dir === "commands" && /^subtask:/m.test(fm)) {
      findings.push(`.opencode/${dir}/${e}: subtask is V1; use subagent`);
    }
  }
}

// --- report ----------------------------------------------------------------
if (findings.length === 0) {
  console.log("eval-consistency: PASS (artifacts present, done-surfaces name qa-gate, no raw-sloplint/prose drift, backend config mandated)");
  process.exit(0);
}
console.error(`eval-consistency: ${findings.length} issue(s):`);
for (const f of findings) console.error("  - " + f);
process.exit(1);
