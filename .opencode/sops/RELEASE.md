# SOP — Release readiness

Use for a production rollout or changes to deployment or migrations. This is a
checklist for the release owner, not a deploy command. `/ship` verifies the diff;
it never authorizes or performs a deployment. Record project-specific commands,
thresholds and owners in the existing runbook or TRD rather than here.

1. **Prepare.** Name the release owner, artifact/revision, target environment,
   rollout order, approvals, on-call contact, and abort criteria. Keep dev,
   staging and prod configuration and access separate. Validate required env
   variables; inject secrets from the approved store, never from committed files
   or logs. Verify dependencies, CI and release evidence per [QUALITY_GATE.md](QUALITY_GATE.md).
2. **Rehearse.** Promote the same artifact through production-like staging;
   smoke critical journeys and exercise failure/rollback. For web releases,
   cover critical routes and end-to-end flows in a browser on the release
   candidate. Include relevant visual/reference and responsive inspection,
   navigation, interactions, and loading/error states per [G5](QUALITY_GATE.md#gate-5--browser-and-visual-verification-web).
   Scale beyond diff checks by application complexity and rollout risk; reuse
   valid evidence for the same candidate and save only useful or required
   screenshots. For data changes use [the backend migration rules](stacks/_backend.md#database--migrations) and
   rehearse on an isolated fresh database **and** representative existing data.
   Verify duration/locks, old/new app compatibility, and post-migration data
   invariants. Prefer expand → backfill → switch → contract when versions overlap.
3. **Protect and roll out.** Before risky migrations, verify an accessible backup
   or recovery point, sandbox restore evidence, recovery time and tolerated data
   loss. Record separate app and database recovery steps and their owners. Prefer
   staged rollout where supported. Reverting app code does not undo a schema
   change: choose a tested down migration, forward fix, or restore with an explicit
   data-loss decision. Pause before irreversible work if recovery is unproven.
4. **Verify and observe.** Check readiness/health and real critical journeys in
   the target environment; check error rates, latency and important job/data
   signals against thresholds during a named observation window. Use structured,
   correlated logs, redact secrets and sensitive data, and verify alert delivery.
   Stop or roll back on agreed criteria, then recheck health and data integrity.
5. **Record.** Note artifact, target, time, owner, migration/backup reference,
   check results, monitor/alert links, any rollback and outstanding risks in the
   release record. Never imply success if an applicable check was not observed.

For significant decisions (architecture, data ownership, security boundaries or
hard-to-reverse trade-offs), record a short ADR following
[CONTEXT.md](CONTEXT.md#3b-source-of-truth--read-in-this-order). No ADR is needed
for routine implementation choices.
