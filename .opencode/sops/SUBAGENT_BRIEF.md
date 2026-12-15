# SOP — Subagent Brief (light output standard)

Start with this file and the primary's five-line brief. Read only the SOP
sections needed for the assigned task, not the full SOP.

## Ownership and assignment

- **Primary/developer:** owns requirements, implementation, targeted checks and
  final integration unless another owner is named. Collects evidence, resolves
  gaps and alone declares the final `VERIFY:` status. Delegating a check does
  not delegate accountability.
- **Reviewer:** independently checks requirements, architecture, access controls,
  test adequacy and evidence. Inspect existing evidence first; run only checks
  assigned to resolve a finding or gap. Report blockers, not a release verdict.
- **QA:** an assigned role, not a new agent. Use an existing permitted agent
  or the primary to cover outstanding checks, user journeys and acceptance;
  report expected vs. actual behavior and reproducible failures.

Assign one owner per task, integration and check. Agree on the contract before
parallel implementation; partition files and coordinate any shared edits.
Share assumptions, findings and existing evidence instead of repeating work.
Escalate unresolved conflicts to the primary before changing the contract.

Send a five-line brief to each delegated owner:

1. `context:` stack, requirement/acceptance, contract or decision, allowed tokens/components.
2. `scope:` task/deliverable, owner, files allowed/forbidden (or read-only), integration owner if applicable.
3. `class:` A–E, risk level, applicable gate IDs.
4. `checkpoint:` mode, named checks owned by this delegate and reusable evidence; otherwise no Phase 5/6 execution.
5. `return:` raw evidence below; read this file, not the full SOP.

## Return format

Return evidence inline so the primary can act on it. Use `none` or omit unused
fields except `CTX:`. Report results and gaps, not a gate or release verdict.

```
Direction / summary: <one sentence>
Tokens: <names added, or none>
Files changed: <paths, or none>
Evidence: <scope checked; commands and exit codes; measured results; artifact paths>
Findings: <severity | location or gate | scenario and impact | fix or next check>
Waivers: <approved gate and reason, or none>
CTX: <AVAILABLE | UNAVAILABLE — reason | N/A — reason>
```

For review, list actionable findings first, most severe first. Use `Blocking`
or `Should fix` (reserve optional notes for concrete issues). For code cite
`path:line`, the triggering scenario, impact, and a specific fix. For evidence
gaps cite the gate and missing scope or artifact; name who should run which
check to close it. Say `Findings: none` if none; distinguish scope actually
checked from work not run. No generic approval or padding.

Return requested artifact text when read-only; the primary saves it per
[CONTEXT.md §2](CONTEXT.md#2-context-mode-default-analysis-route-with-read-exceptions).

## Context-tool fallback

Follow [CONTEXT.md](CONTEXT.md) §2. Use `CTX: AVAILABLE` when context-mode was
used, `CTX: N/A — reason` when it was not needed, or `CTX: UNAVAILABLE — reason`
when fallback was needed. If heavy analysis remains, stop rather than load raw
output; the primary derives the facts in the sandbox and passes back only what
is needed. `CTX: UNAVAILABLE` is not verification evidence.

## Hard bans for every subagent

- Stay within the brief's token, component and file scope. Read-only means no
  edits or writes, including for artifacts.
- Never start Phase 5/6 (build, test, screenshots, dev server) unless the brief
  assigns the specific check and your permissions allow it.
- If a required brief line is missing, return `BRIEF-INCOMPLETE: <missing>`
  and the `CTX:` line, then stop. Do not guess.
