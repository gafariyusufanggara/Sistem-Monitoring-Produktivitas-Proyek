---
description: "Audit existing UI for visual quality, accessibility, and performance. Scope browser checks and screenshot evidence to the target and its risk. Reports findings by severity."
agent: ui-designer
subagent: false
---

Audit only. Do not rewrite unless the user asks for the fix afterwards.

## Inputs

- Target: a route, an HTML file, or a component directory. If not stated, ask
  which one in one line.

## Procedure

### 1. Detect the system

Framework, Tailwind version, tokens, component library, dark mode
(`.opencode/sops/STACKS.md` phase 0b + one `stacks/*.md`). State it in one line.

### 2. Deterministic pass

For web, decide once whether to render **before** running `qa-gate`: reuse an
explicit choice, otherwise ask. Reuse valid evidence that covers the audit
scope. If a new run is needed, use the applicable command:

```bash
rtk node .opencode/scripts/qa-gate.mjs <target> --no-status
rtk node .opencode/scripts/qa-gate.mjs <ui-dir> --url <preview-url> --no-status
rtk node .opencode/scripts/qa-gate.mjs <target> --static --no-status
```

Use the preview URL for served routes; if rendering was declined, use only the
`--static` form, skip step 4, and report "not visually verified". All audit runs
keep the built-in app scope and leave `.opencode/gate-status.json` untouched.
Diagnostics neither update release evidence nor grant a waiver. Raw `sloplint`
is only for debugging the linter. For native, skip web commands and use G6b
device checks if requested.

For exported HTML/CSS, use the optional second opinion in `DESIGN_LAW.md` only
if it can resolve a finding. Report raw counts: FAIL, REFLEX, WARN.

### 3. Seven-view walk (refactoring-ui)

In causal order, reading `.opencode/skills/refactoring-ui/references/`:

1. Hierarchy (02)
2. Layout and spacing (03)
3. Typography (04)
4. Colour and contrast (05)
5. Depth and shadows (06)
6. Imagery (07)
7. Finishing touches (08)

### 4. Real rendering

For native or declined web rendering, skip this step and report the scope
actually checked. Otherwise use G5 to select affected routes, interactions
and relevant widths from the live `qa-viewports.mjs` policy. A broad audit of
new layouts may need full coverage; an isolated audit need not sweep every
breakpoint. Inspect overflow, focus, layout and promotional hero fit where
relevant. Reuse valid evidence and check only gaps. Render evidence proves
nothing about interactions by itself. Save screenshots only when useful or
required.

If accessibility or performance is in scope, reuse applicable `qa-perf`
results or run the relevant checks on a production preview. Use Chrome DevTools
only for unresolved gaps or runtime diagnosis. Report unmeasured checks as such.

### 5. Judge

Apply the anti-slop test from `.opencode/sops/DESIGN_LAW.md`:
- Could the theme be guessed from the category alone?
- Does it survive the squint test?
- Could any product own this, or is it generic?

## Report

```
## Verdict
<one line: findings and scope checked; say static-only/unverified where applicable>

## Blocking
- [<rule id or gate>] <issue> — <evidence: file:line or screenshot> — <fix>

## Should fix
- ...

## Nitpicks
- ...

## Numbers
qa-gate: N FAIL / N REFLEX / N WARN
a11y: N critical
LCP: x.x s   CLS: 0.0x
Browser/visual: <target, browser, viewport, checks, result, limitations>
Screenshots: <paths if captured>
```

Rank by severity, most damaging first. Every finding cites evidence. If the UI
is clean, say so in one line and stop.
