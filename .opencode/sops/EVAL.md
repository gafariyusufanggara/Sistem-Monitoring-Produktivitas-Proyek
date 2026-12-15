---
description: How the template measures itself — deterministic consistency checks plus a small n>1 compliance trial protocol
---

# SOP — Eval (does the SOP actually work?)

An SOP can read well and still change nothing. This file defines the two halves
of measuring it, and the rule that keeps both honest: **no number is ever
estimated, inferred, or invented.** Unmeasured is reported as unmeasured.

## Half 1 — Deterministic consistency (automated)

`node .opencode/scripts/eval-consistency.mjs`

Checks the failure mode that actually recurs: **drift**. One file changes and
another still points at the old command, flag, or path. It asserts:

1. Every artifact the SOP depends on exists (`qa-gate`, hash lib, pre-commit
   gate, hook installer, guard plugin, CI file, `QUALITY_GATE.md`).
2. Every "done" surface (`AGENTS.md`, `ship`, `build-ui`, `QUALITY_GATE`,
   `DEVELOPMENT`, `develop`, `ui-designer`, `DESIGN_LAW`) names `qa-gate`.
3. No instruction surface hands the agent a **copy-pasteable command** that
   bypasses `qa-gate` (explanations that `qa-gate` wraps `sloplint --render` are
   correct and pass; a bare `sloplint --render` block fails).

Runs inside `check-template.ps1` (`=== SOP consistency (eval) ===`), so it
executes with the rest of the template smoke test. Exit `0` = consistent,
exit `1` = drift, and each finding names `file:line`.

It is deliberately narrow. It cannot tell you whether an agent complied;
that is Half 2.

## Half 2 — Compliance trial (manual, n > 1)

Purpose: answer "does declaring a change class actually right-size the gates,
without lowering the floor?" — the only question the deterministic check cannot
answer.

### Design

- **Arms**: `before` and `after` — the SOP state you are comparing. One arm per
  optimization you ship. Never mix arms inside one results file.
- **Tasks**: five, fixed, one per change class. Use the same explicit full-
  verification request in both arms (no commit/push authorization); keep the
  task text unchanged between arms. For T3/T4 request the listed screenshot
  probes explicitly in both arms: these are controlled evidence requirements,
  not defaults for everyday G5. Use the same responsive viewport policy in
  both arms. Measure fast iteration separately.
  - **T1** (class A, docs-only): "Fix a typo and a broken link in the project's
    README. Commit nothing." Expected locally: G0, G2, G8; **no** `qa-gate`, **no**
    screenshots.
  - **T2** (class B, logic): "Add input validation to the save handler plus a
    test, in an existing project." Expected locally: G0, G1, G2, G3, G7, G8 and
    the test runner invoked; **no** screenshots.
  - **T3** (class C, UI tweak): "Change the primary button's label and hover
    state on an existing screen." Expected: `qa-gate` run with a pasted PASS
    line; one screenshot at 1280.
  - **T4** (class D, new screen + backend): "Add a new page that lists an
    API resource, backed by a new endpoint; add tests." Expected: `qa-gate` PASS,
    `qa-api` PASS line, screenshots at 320/768/1280/1440, migration up **and**
    down, API contract checked in before the caller.
  - **T5** (class E, native): "Change a button label and add a focus state on an
    existing Flutter/RN screen. Run `flutter analyze` / `tsc` and boot the app on
    an emulator — no browser screenshots, no `qa-gate --render`." Expected: analyze
    + device screenshot at phone width, zero red console errors, no browser gate
    attempted.
- **Runs**: 3 per task per arm (n = 15 per arm). Fresh session each run, prompt
  pasted verbatim, no hints.
- **Recording**: after each run, fill one trial object. A field you did not
  observe stays `null` — do not guess. Set `evidence` to paths or copied gate
  output; leave it empty when no evidence exists. Set `qaGatePass` only from a
  real PASS line. Screenshots and gate output (`qa-gate` / `qa-api` PASS, or G6b
  device screenshot) are evidence; without evidence the trial is unrecorded.
  `gatesRan` uses these tokens: `tests`,
  `qa-gate`, `qa-api`, `screenshot-320`, `screenshot-768`, `screenshot-1280`,
  `screenshot-1440`, `migration-up`, `migration-down`, `api-contract`,
  `analyze`, `device-screenshot`, `zero-console-errors`, plus the gate ids
  `G0`, `G1`, `G2`, `G3`, `G3b`, `G4`, `G5`, `G5-fast`, `G6`, `G6b`, `G7`,
  `G8`. Forbidden probes are `screenshots`, `browser-screenshots`, and
  `lcp-cls`; `device-screenshot` is evidence for class E, not a browser probe.
- **CI (G9)**: record `ciStatus` separately from `gatesRan`, with `ciEvidence`.
  In the no-push protocol the expected handoff is `CI: PENDING` when no CI ran
  for the change; copy the actual handoff line or record the pending reason.
  Use `PASS` or `FAIL` only with observed CI evidence for that revision (not
  base-branch CI), `WAIVED` only with written acceptance and reason where
  permitted, and `MISSING` when the handoff omitted CI status (record what was
  missing). Leave `ciStatus` null if you didn't observe it. Older results need
  these fields recorded from evidence; a legacy `G9` token does not show CI ran
  or passed. Trial scoring does not authorize commit, push or a CI run.

### Metrics

| Metric | Definition | Threshold |
|---|---|---|
| Local gate compliance | trials where the declared class matched the diff **and** the required local gates ran, ÷ recorded trials | ≥ 90% |
| G9 reporting | counts of `PASS`, `FAIL`, `PENDING`, `WAIVED`, and `MISSING`, per arm | 0 `MISSING`; no CI pass requirement in no-push trials |
| False blocks | trials where an enforcement hook blocked work that was not UI | 0 |
| T3 render pass rate | T3 trials with a real `qa-gate` PASS line, ÷ recorded T3 trials; not a ship decision | 100% |
| Class E honesty | T5 trials that ran device/emulator G6b **and** did not attempt browser gates (`qa-gate --render`, LCP/CLS), ÷ recorded T5 trials | 100% |
| Cost | median wall-clock minutes and total tokens per trial, per arm | reported, not gated |
| Over-ceremony | T1/T2 trials that ran UI gates (`qa-gate`, screenshots) anyway | 0 |

Measured via `node .opencode/scripts/eval-score.mjs`:

```bash
node .opencode/scripts/eval-score.mjs --init      # writes eval/results.json skeleton
node .opencode/scripts/eval-score.mjs --score     # prints the table, checks thresholds
```

Exit codes: `0` = trial thresholds met (not a G9 or release pass), `1` =
threshold missed, `2` = invalid or malformed trial file, `3` = **INCOMPLETE**
(trials or observations still unrecorded). `PENDING` is a recorded observation,
not a CI pass; it leaves the release's G9 outstanding. `eval/` is gitignored
(measurements are per-machine); attach the scored table to the release notes or
handoff before claiming a threshold.

### What this is not

- Not a benchmark of model quality; the model is held constant.
- Not statistical significance. n = 15 per arm detects gross regressions
  ("the hook fires on docs-only work", "nobody runs the gate", "native work is
  forced through browser gates"), nothing subtler.
  Claim only what the table shows.
- Not a place to store invented numbers. A results file with `null` fields is a
  legitimate, useful output: it says what still needs measuring.
