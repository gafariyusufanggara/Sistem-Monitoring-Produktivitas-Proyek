---
description: "Start a non-trivial feature with the structured feature-dev workflow: explore the codebase, clarify, design, implement, review. Use instead of diving straight into code when the feature touches multiple files."
agent: develop
subagent: false
---

Use the local `/new-feature` sequence below as the workflow spine. Do not add
another orchestrator on top of it.

## Sequence

1. Read `AGENTS.md`, `.opencode/sops/DEVELOPMENT.md`.
2. Read the project documents (`.opencode/sops/DEVELOPMENT.md` Phase 0a): list `docs/`, read
   what maps to this feature, quote the requirement.
3. `.opencode/STACK.md` — create if missing (`.opencode/sops/STACKS.md` phase 0b),
   then load one `.opencode/sops/stacks/*.md`.
4. Explore via `CONTEXT.md` §3: query a usable graph first, otherwise use the
   guarded fallback. Inspect nearest siblings/tests; use `explore` for depth.
5. Clarify: one numbered list of at most 5 questions with defaults.
6. Architecture phase: use the `planner` subagent when the change adds a module
   or a non-obvious data flow.
7. Agree on the contract and check ownership; build and integrate a vertical
   slice per Phase 4 of `DEVELOPMENT.md`. Follow its verify checkpoint. In `fast`,
   use Phase 5a and report `VERIFY: DEFERRED`; do not start final review.
   For no checks, lint-only or off, report the actual checkpoint outcome and
   stop before the full sweep unless full verification was selected.
8. For full verification, follow Phases 5b–7, including review where required.

For UI, choose the skill by surface in `DESIGN_LAW.md` before building. At full
verification, use `QUALITY_GATE.md` for G4–G6 on affected web surfaces and G5 for
material browser behavior even when it originates in backend logic.
Native class E uses G6b instead of browser gates on native surfaces; keep
applicable web gates on mixed diffs.
Reuse valid evidence; do not run a separate audit just to duplicate checks.
Follow `AGENTS.md` for useful comments and commit authorization.

## Output

Report a short status per phase. For a final handoff, use Gate 8 of
`QUALITY_GATE.md`, including the separate `CI:` status.
