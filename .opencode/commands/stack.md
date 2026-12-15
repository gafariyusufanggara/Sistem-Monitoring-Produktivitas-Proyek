---
description: "Detect the project stack, write .opencode/STACK.md, and report which MCP servers and skills apply. Use at the start of a session, when the stack is unclear, or after switching projects."
agent: develop
subagent: false
---

Read `.opencode/sops/STACKS.md` and execute phase 0b only (stack detection).

## Procedure

1. Detect with one batch call, using the exact command list and queries in
   `.opencode/sops/STACKS.md` §1 — copy them verbatim; do not re-derive your own
   (a private copy is how the list drifts out of date). Commands run from the
   session cwd; if the session cwd is not the project root, use absolute paths or
   `cd <project-root>` first.

   A command that fails is information, not an error: `rtk json package.json` fails
   when the file is absent, and `rtk find` prints `0 for <pattern>` when nothing
   matches. Never re-run a failing command with different flags to "fix" it.

2. Fill `.opencode/STACK.md` from `.opencode/sops/stacks/_template.md`. Create
   the folder if needed. Overwrite an existing file only when the user asks for a
   re-detect. Report which `.opencode/sops/stacks/*.md` file applies.

3. For web UI, read the supported-device requirements from `docs/` and run
   `rtk node .opencode/scripts/qa-viewports.mjs`. Report the effective policy,
   source, and viewports. Record them as a summary in `.opencode/STACK.md` when
   writing it. QA reads live policy, never the generated summary. If docs say
   desktop-only but the policy is missing or conflicts, surface the mismatch
   and ask for confirmation before changing `docs/qa-viewports.json`. Missing
   policy keeps responsive coverage; invalid policy blocks UI verification.
   For non-web projects, report web viewports as not applicable.

4. Report:

```
Stack: <framework> / <language> / <package manager>
Styling: <...>   Components: <...>   Dark mode: <...>
Test: <...>   Lint: <...>   Typecheck: <...>
Build: <command>   Dev: <command> on :<port>

MCP for this stack: <list>
Skills for this stack: <list>
Commands to verify: build / typecheck / lint / test
Web viewport policy: <mode and source>; G5 fast/full: <sizes or N/A>
```

## If nothing is detected

If none of the stack signals apply, stop and use the exact wording in
`.opencode/sops/STACKS.md` §3.

Do not guess. Do not scaffold uninvited.

## If the stack is out of scope

If a manifest exists but the stack is not in the supported table, stop and say it
is outside this template's web scope — see `.opencode/sops/STACKS.md` §3 for the
exact wording. Do not improvise a stack file or force a web assumption onto it.

## If detection is partial

Say what is missing rather than filling it with a default. Example:

> Framework detected (Vue 3 + Vite). No test runner and no lint config found.
> Verification will be build + `vue-tsc` only unless you want one added.
