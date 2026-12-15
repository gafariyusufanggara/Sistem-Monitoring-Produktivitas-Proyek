# SOP — Development (phases 0-7)

Use the smallest workflow that proves the change. This file owns **when** to
verify; [QUALITY_GATE.md](QUALITY_GATE.md) owns **what** passes and the evidence.
Keep outputs short: command/check, exit code, and actionable failures; keep
full logs and screenshots as artifacts instead of copying them into chat.

## Phase 0a — Ground the task

Discover relevant `docs/` requirements and quote the constraint before editing;
if there are none, state the user's requirement. Read only what affects the
change. Report code-vs-doc conflicts. Use real project code or official docs to
verify unfamiliar APIs. Do not invent missing behavior or edit docs unasked.

## Phase 0b — Detect the stack

Use `.opencode/STACK.md` and the matching file under `stacks/`. If the stack
record is missing or outdated, follow [STACKS.md](STACKS.md). Confirm commands
against manifests or project scripts. Do not guess a framework or scaffold into
an unknown repo. For greenfield work, use the official CLI, organize by feature,
follow backend conventions, and keep tests with the existing test layout.

## Phase 1 — Understand the code

Read the nearest implementation and tests. For broad exploration, follow
[CONTEXT.md](CONTEXT.md) §3: query a usable graph before bulk grep. For a known
small scope, skip the graph query and follow CONTEXT.md §2 for file reads.
Run `rtk node .opencode/scripts/preflight.mjs` for `GRAPH:` and `VERIFY-MODE:`.
Use `--build` only when a graph is needed:
check `.graphifyignore` against the real project first (exclude generated files,
dependencies, secrets and scratch; preserve relevant source/docs), then remove
its `TEMPLATE STARTER` marker. On graph failure, report it and use the CONTEXT
fallback; do not bypass the guard. Use `explore` for broad unfamiliar scope.

## Phases 2–3 — Plan in proportion to the change

- Known one-concern fix: plan inline; ask only about decisions that materially
  change behavior or scope. Use `planner` for new modules, unclear contracts,
  or non-obvious data flow; agree on material product/design decisions first.
- `rtk node .opencode/scripts/classify.mjs --files <comma-separated-paths>`
  gives a preliminary class for known paths. Classify the actual diff with
  `rtk node .opencode/scripts/classify.mjs` before final verification; note or
  isolate unrelated work. Raise the computed class if the impact warrants it;
  never lower it. Use [QUALITY_GATE.md](QUALITY_GATE.md) for final gate coverage.
- Choose L0–L3 and applicable gates in QUALITY_GATE.md before implementation;
  assign each check once. Small, isolated fixes can use the Fast-path below.

## Phase 4 — Build a vertical slice

**Requirement → Technical contract → Implementation → Integration → Verification → Complete.**

1. Identify acceptance criteria, business rules and dependencies. Agree on the
   data model and API contract before callers or parallel work, including errors
   and authorization. Record assumptions and resolve contract changes together.
2. Implement the smallest usable slice in a practical sequence. A single agent
   may build data/logic first and then UI. Parallel client/server owners use the
   same contract, disjoint files and a named integration owner (default: primary).
   Follow adjacent patterns; route UI through [DESIGN_LAW.md](DESIGN_LAW.md).
3. Connect the real layers. Temporary mocks may unblock iteration or isolate
   tests, but production behavior and final acceptance must not depend on them.
   Cover loading, empty, error and success states where applicable. A focused
   preview is implementation feedback, not final visual evidence.
4. Verify the integrated slice against acceptance and applicable gates before
   marking it complete or proceeding to dependent work. Internal features can
   prove their real caller or boundary without inventing a UI.

### Build guardrails
- Write a failing regression test before a bug fix when a runner exists;
  cover new behavior with tests. Report a missing runner; do not add one unasked.
- Apply G7's security triage and lightweight threat model before sensitive
  changes; record `reviewer` guardrails and re-review before Done, even in fast
  mode. Validate at boundaries, encode output, and never leak credentials.
- Server/schema changes must create `qa-api.config.json` if missing. Follow
  [stacks/_backend.md](stacks/_backend.md) for API contract before callers, smoke
  coverage, migrations and rollback. Pin lockfile changes and run the dependency
  audit when dependencies change; fast mode does not postpone that audit.

### Verify checkpoint (beginning of verification, not after each edit)

Read `.opencode/verify-mode` via preflight. It is a local preference, separate
from `STACK.md`; missing or invalid values default to `fast`. Read once per task
and don't turn a one-off answer into a persisted preference without permission.

| Mode | Ordinary coding task |
|---|---|
| `fast` (default) | Scoped checks once per coherent change, no confirmation prompt. |
| `auto` | Run full verification for the final diff without prompting. |
| `ask` | Ask once: full now, no checks (`DEFERRED`), or scoped lint only (`LINT-ONLY`). |
| `off` | Skip ordinary verification only with the user's explicit written waiver and reason; otherwise defer. |

`/ship` or an explicit request for full verification selects **full** for that
run regardless of the stored mode, without changing the preference. It does
not imply permission to commit, push or open a PR. Class A needs only applicable
lightweight checks locally; never start a full build/browser run just for it.

## Phase 5a — Fast iteration (not a release gate)

1. Review the diff once. Check syntax/lint/format for changed files where the
   project has supported commands. Run an affected typecheck and the nearest
   impacted tests when the stack offers scoped commands. If a check cannot be
   scoped (e.g. project-wide `tsc`), defer it rather than inventing flags or
   silently running the full suite. Use no new dependency for verification.
2. Skip full build, whole-repo checks, `qa-api` coverage/smoke, `qa-gate` render,
   screenshots, device sweeps and the final handoff ceremony by default. Keep
   required early security review and use a focused runtime check when needed
   to resolve a material risk. If risk warrants full verification now, state
   why and run it or report the blocker; don't claim success from partial checks.
3. For an iteration update, report actual results and `VERIFY: DEFERRED` with
   the remaining work, even if all scoped checks passed. `VERIFY: LINT-ONLY`
   is only for the explicit lint-only choice. Name failures or unavailable tools;
   don't claim Done. Rerun a check only when its input changed or a failure was fixed.

### Fast-path — small, known change

One concern, known files (one or a few), no new module, shared API/token,
auth/network/persistence, schema, dependency, or layout change. Keep the plan
inline and skip graph construction. Confirm the scope: `classify.mjs` must print `CLASS: A`
or `CLASS: B` on the actual diff; other classes or expanded risk take the normal
flow. Fast-path shortens planning only; it does not drop gates when shipping.

## Phase 5b — Full mechanical verification

Use the class table in [QUALITY_GATE.md](QUALITY_GATE.md) and the detected
stack's **Verify** commands (`rtk` prefix). Class A: scoped lint if applicable;
B–E: applicable build, typecheck, lint and tests for G2/G3.

For each affected server/schema, use G3b's required
`rtk node .opencode/scripts/qa-api.mjs --dir <backend-dir>`. Plan it before
separate backend test runs: if it runs the same required suite on the same
unchanged inputs, reuse its test result for G3. Run only the remaining checks
(e.g. build, typecheck, lint or suites not covered). Status-code smoke and
coverage do not replace behavioral integration evidence. A standalone test run
cannot replace G3b or its fresh backend status.

Reuse evidence only where scope and inputs match the final diff. Classify
again if scope changes. A failed/incomplete gate blocks unless explicitly
waived where permitted; do not present partial results as a release pass.

## Phase 6 — Full browser, visual and device verification

Apply gates per affected surface, not just the highest class label. For web
C/D keep G4 `qa-gate` with render and release status (point SPAs at a production
preview URL). For D, use G6 `qa-perf` on the production preview; use Chrome
DevTools only for diagnostics or gaps. Scope G5 by risk: batch related edits,
check affected routes and journeys, and retain screenshots only when useful or
required. A low-risk change can need G4 without a separate browser session or
screenshot. Native E uses G6b device/emulator evidence, not browser gates. No
second prompt; report missing required tooling or evidence as unverified.

## Phase 7 — Review and hand off

For full verification, use `reviewer` for multi-file code diffs and changes to
auth, input, network, file I/O or dependencies, and for D/E. An isolated logic
fix with regression proof can self-review. Review audits evidence; the primary
or named QA owner closes verification gaps per `SUBAGENT_BRIEF.md`. The primary
resolves blockers and owns the final verdict. Use `ui-designer` for design
audits, not to run the primary's release checks.

Report results with Gate 8's evidence; paste `GRAPH:` and `VERIFY-MODE:` from
preflight and validate with `rtk node .opencode/scripts/handoff.mjs <file>`.
A format PASS does not make the change Done. Report local `VERIFY: PASS` only
when the applicable local checks passed; preserve the CI requirement in G9.
Never claim unmeasured results or silently waive work. Do not commit unless asked.
