---
description: "Run full verification for the final diff, with class-specific evidence and review. Does not commit or push."
agent: develop
subagent: false
---

Use `.opencode/sops/DEVELOPMENT.md` and `.opencode/sops/QUALITY_GATE.md`. Reuse
existing work; do not start a new build/implementation cycle just to ship.
Ground any remaining implementation in the relevant project docs and stack.

## Verify checkpoint

`/ship` selects **full** verification for this run, regardless of the stored
`.opencode/verify-mode`. Do not change the stored preference or ask again for
browser or device verification. Do not commit, push or open a PR unless asked.

1. Reuse Phase 1 preflight evidence or run it if missing. Compute the final
   class with `rtk node .opencode/scripts/classify.mjs`. Run only applicable
   gates, retaining gates for all affected surfaces.
2. Confirm the final risk level and reuse valid evidence per `QUALITY_GATE.md`.
   Run outstanding Phase 5b checks, including `qa-api` for affected server/schema.
3. Run outstanding Phase 6 checks for affected surfaces. Keep C/D `qa-gate`
   render with release status and D G6 (`qa-perf` on production preview);
   diagnostic `--no-status` runs do not write required G4 status. Follow G5
   for journeys and visuals, and G6b for native device evidence.
4. Review per G7 and report per G8, including `VERIFY: <actual status>` and
   `CI: <actual status>` for the revision. Use `handoff.mjs` for format. If
   anything is blocked or incomplete, name the gate and next action; don't claim Done.
