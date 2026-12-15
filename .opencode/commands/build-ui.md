---
description: "Build or redesign UI: pick a direction, build the hero or core flow first, then verify by risk. Use Hallmark for expressive pages and the existing design system for task-led UI."
agent: ui-designer
subagent: false
---

Choose the `DESIGN_LAW.md` archetype. For an expressive web page load
`.opencode/skills/hallmark/SKILL.md` and use the flow below. For task-led web UI,
use the existing system and refactoring-ui; build the core task instead of a
hero and skip theme dealing. For native use the project system and G6b rather
than this web flow. The project SOP owns browser timing and evidence (G5):
Hallmark's early hero render is optional here, and its render tier does not
replace required interaction tests.

## Arguments

- `<prompt>` — build something new.
- `redesign <path>` — full redesign keeping content and wiring.
- `audit <path>` — follow `/ui-audit` instead; no edits or release status updates.

Hallmark never touches an existing design unless the user names it. If the user
asked for a new feature in an existing app, use the app's own system instead and
say so.

## Flow pinning

0. Pre-flight: detect the stack (`.opencode/sops/STACKS.md` phase 0b) and load one
   `.opencode/sops/stacks/*.md`. A locked `docs/DESIGN.md` or root `DESIGN.md`
   takes precedence over Hallmark themes.
1. Ask once for missing material, audience, use, or tone. Never invent material.
2. On the Hallmark path, shape the page, then name it.
3. Deal a theme (`rtk node .opencode/skills/hallmark/scripts/theme.mjs deal`) only
   when using Hallmark without a locked system or a custom direction.
4. Load only applicable references: Hallmark gates and layout/imagery/craft as
   needed for expressive web; existing system and refactoring-ui for task-led web.
5. Build the promotional hero or task-led core flow first. Use a focused
   preview only to resolve a material uncertainty. If it runs `qa-gate`, pass
   `--no-status` for diagnostics, not release evidence. No automatic screenshots.
6. Use the Phase 4 verify checkpoint in `DEVELOPMENT.md` once. For fast
   iteration use Phase 5a (`DEFERRED`); for explicit lint-only run scoped lint
   (`LINT-ONLY`); for no checks or off report `DEFERRED` unless a permitted
   waiver was accepted. Do not start the final sweep on those paths.
7. For full, follow Phases 5b–7. Reuse valid evidence and run only missing
   checks, including G4 `qa-gate` with render and release status when required.
   Follow G5 for visual and interaction coverage, G6 for web a11y/performance,
   and G6b on native. Resolve FAIL and record any permitted REFLEX exception.
   Review and hand off under G7/G8. Report which UI evidence is still missing.

## Output

```
Direction: <one sentence>
Files: <paths>
qa-gate: <PASS/FAIL, exit code, counts>
Browser/visual: <routes, checks, result or reason not run>
Screenshots: <paths if captured>
Waivers: <gate + evidence + reason, or none>
Not done: <what and why>
Next: <one action>
```

Never describe the design in adjectives. Show the evidence.
