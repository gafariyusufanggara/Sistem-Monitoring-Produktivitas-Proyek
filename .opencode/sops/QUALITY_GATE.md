# SOP — Quality Gate (Definition of Done)

Done = every applicable gate passed, or explicitly waived where permitted with
written user acceptance. This checklist is for **final verification**, not every
edit. Use [DEVELOPMENT.md](DEVELOPMENT.md) for scheduling and `fast` mode.

## Triage

Use the actual diff's `classify.mjs` result as the minimum. State the final
class; use the highest applicable class **and** keep gates from any other
affected surface (e.g. backend and web/native). Shared UI, tokens, layout
primitives and redesigns are D; do not downgrade for a small line count.

| Class | Trigger | Gates |
|---|---|---|
| A | Docs/comments/config/deps only | G0, G2 (scoped lint; audit on dep changes), G8, G9 |
| B | Logic, no user-visible UI change | G0–G3, G3b if server/schema, G7 as needed, G8, G9 |
| C | Existing web UI tweak | G0–G2, G3 if logic, G4, G5-fast, G7 as needed, G8, G9 |
| D | New/redesigned web screen or shared layout/UI | G0–G2, G3 if logic, G4, G5-full, G6, G7, G8, G9 |
| E | Native UI (React Native / Expo / Flutter) | G0–G3, G6b for native surfaces, G7, G8, G9 |

G3b applies to every affected server/schema. Apply G5 to material browser
behavior even when the change starts outside UI code (see G5). G7 applies to
multi-file code changes or risk-sensitive changes, not clean class-A docs work.

## Progressive verification (L0–L3)

Select a level and applicable gates before implementation, then confirm both
against the final diff. A–E determines **which gates**; L0–L3 determines **depth**;
[DEVELOPMENT.md](DEVELOPMENT.md) owns **when** to run them. Neither a low level
nor a saved mode overrides mandatory security, integration, or release checks.

| Level | Risk | Verification |
|---|---|---|
| L0 | Wording, formatting, non-runtime metadata | Review the diff and affected references; scoped lint if applicable; no runtime suite. Instruction or config changes that alter behavior are not automatically L0. |
| L1 | Isolated CSS, component, form or utility change | Use affected lint/tests and focused behavior or visual checks as applicable. |
| L2 | Feature, API integration, CRUD, or business logic | Relevant unit, contract and integration tests, typecheck where applicable, and affected user journeys against acceptance criteria. |
| L3 | Auth/permissions or other security-sensitive changes, migrations, shared architecture, dependencies or release | Select comprehensive applicable build, lint, type, unit, integration, E2E, security and regression checks based on blast radius. Not every suite is applicable. |

Batch coherent edits; run scoped checks first and avoid whole-repo runs after
each edit. Scoped evidence counts at final verification only if it covers the
required gate. Assign one runner per check. Reuse unchanged evidence; after a
fix rerun the failing check first, then any other invalidated checks. Escalate
on expanded impact or findings; stop when acceptance and all required gates
are covered.

Record one short row per required check: `task/requirement | level | gate |
owner | check + exit/result | inputs/artifact | later change / remaining work`.
Treat FAIL, incomplete and not run separately; never reuse an invalidated result.
CSS invalidates affected visuals; shared components their consumers; API changes
contract and caller tests; schema changes migration and DB tests; dependencies
build/compatibility/audit; auth changes authentication and authorization tests.

## Gate 0 — Requirement traceability

- [ ] Quote the relevant requirement; say when sourced from the user instead of
  project docs. For material behavior, reuse its ID (e.g. `REQ-AUTH-001`) or a
  stable link: requirement → feature/task → code → test → evidence. Keep this
  inline for small changes; report product, stack or design conflicts.
- [ ] Verify unfamiliar library APIs against the repo or official docs this session.

## Gate 1 — Correctness (B–E)

- [ ] Run the changed behavior. Cover network failures, empty results and invalid
  inputs where applicable. No unjustified type escapes, dead code, debug logs,
  TODOs, or hardcoded credentials.

## Gate 2 — Mechanical checks and dependencies

- [ ] Use detected stack's **Verify** commands (`rtk` prefix): build, typecheck,
  lint and tests where applicable; class A only scoped lint if supported.
- [ ] No new lint warnings vs pre-change baseline; if no baseline, report count
  and known pre-existing warnings. Don't fix unrelated lint debt.
- [ ] Missing required commands = report the gap (`N/A` only if truly inapplicable),
  not PASS. Ask for the command if necessary.
- [ ] Dependency change: pinned lockfile and relevant audit; high/critical
  findings block merge. Use frozen installs in CI.

## Gate 3 — Test coverage (logic)

- [ ] New logic has a behavioral test written with or before it; a bug fix has a
  regression test that fails before the fix. Never skip/delete tests to go green.
- [ ] If no runner exists, report that gap; don't silently add one.

Use only the layers that address the risk and acceptance criteria:

| Layer | Proves |
|---|---|
| Unit | Isolated rules, calculations and edge cases |
| Integration | Real interactions with HTTP, storage and other services |
| Contract | Request/response compatibility, including errors and older callers |
| E2E | Critical integrated user journeys and recovery |
| Visual regression | Intended rendering across supported viewports/themes |
| Accessibility | Keyboard, focus, names, contrast and applicable WCAG criteria |
| Performance | Project budgets on representative workloads |
| Security | Permission boundaries, session and data-handling guarantees |

## Gate 3b — Backend API + DB (server/schema changes)

- [ ] Every affected backend must have `qa-api.config.json`; create it if absent.
  Use [stacks/_backend.md](stacks/_backend.md) for config and verification details.
- [ ] `rtk node .opencode/scripts/qa-api.mjs --dir <backend-dir>` PASS (exit 0):
  tests, applicable coverage, real HTTP smoke (200/400/404, plus 401 with
  `hasAuth: true`), and the hardcoded-secret scan. Require saved evidence.
  Exit 3 means incomplete, not PASS; see the backend SOP for metrics and
  compatibility with older configs.
- [ ] Coverage defaults to a 70% floor. Set a different `coverageMin` in the
  backend config only based on an explicit project baseline or a documented
  quality decision. Do not lower it just to pass a failing gate. Document the
  rationale and a measurable improvement target for any temporary exception.
- [ ] Status smoke is not behavioral QA. Prove the contract and side effects
  with integration tests per the backend SOP (including 401 for protected
  routes and authenticated authorization denials). Verify migration on a fresh
  DB and provide rollback (down migration or documented safe rollback plan).
- [ ] Money/totals recomputed server-side; multi-row writes are transactional.
  Review auth before implementation and again at G7; retain guardrails.

## Gate 4 — Web design floor (C/D)

- [ ] `rtk node .opencode/scripts/qa-gate.mjs` PASS (exit 0, 0 FAIL) with render;
  for SPA assets use `<ui-dir> --url <preview-url>`. Static-only isn't render evidence.
- [ ] Follow [DESIGN_LAW.md](DESIGN_LAW.md): floor and ban list hold; fix REFLEX
  or record an allowed CSS-stamp exception with evidence.
- [ ] Fresh UI input hash and viewport policy in `gate-status.json`; the
  installed hook checks that evidence covers staged inputs. Use `--no-status`
  for diagnostic runs, so they do not replace final evidence. A static result
  is not render evidence, including when a local hook override is authorized.
  CI is a backstop, not proof of G5 behavior or visual inspection.

## Gate 5 — Browser and visual verification (web)

Decide the target routes, journeys, viewport coverage and evidence **before**
opening a browser. Batch related changes, reuse valid evidence, and repeat
only checks invalidated by a change in behavior, appearance or supported devices.
Reuse the Phase 4 full-verification decision; don't ask again.

| Activity | What it proves |
|---|---|
| Browser verification | Actual application behavior in a browser, via a targeted browser test or an interactive check. |
| Visual verification | Inspection of the rendered UI. Use live inspection or inspect a rendered capture; a mechanical render pass alone does not establish visual correctness. |
| Screenshot evidence | A saved image for review, comparison or reporting. It does not prove that interactions or integration work. |

- [ ] **Browser check required** for new pages, major layouts or frontend
  integration, routing/navigation, interactive forms/workflows, UI-facing
  auth/permissions, important CRUD, responsive changes, significantly affected
  shared components and critical user journeys. Cover affected journeys even
  when the change originates in backend logic; this does not add G4/G6 to a
  backend-only diff. A targeted E2E test running a real browser can satisfy
  the functional check without a separate manual session or screenshot.
- [ ] **Extra browser session/visual inspection optional** for isolated
  spacing, color, typography or other non-interactive tweaks when there is no
  meaningful visual or functional risk left. For G5-fast, record what the
  targeted checks or still-valid evidence cover and why no extra check is
  needed. Escalate if, for example, contrast, wrapping, hit area or focus can
  regress. This is not a waiver of G4 render, G6, or project requirements.
- [ ] **Check the affected route/flow**, not every page. As relevant, verify
  render and overflow, console errors, navigation, keyboard/focus, interactions,
  form validation/submission and loading/empty/success/error states. Exercise
  the real API and persistence when required by acceptance; a screenshot or
  mocked browser test cannot prove that integration. Inspect visually where
  appearance or layout is at risk; compare approved references for layout,
  hierarchy, typography, spacing, color and component consistency. Fix material
  deviations, not legitimate responsive adaptations or unspecified pixels.
  Check hero/CTA fold only for promotional surfaces; check sticky UI, reduced
  motion and themes where applicable.
- [ ] **Responsive coverage:** use live `rtk node .opencode/scripts/qa-viewports.mjs`
  policy for final C/D visual checks: C = `fast`, D = `full`. Defaults are C
  1280 and D 320/768/1280/1440; invalid policy blocks, and desktop-only must be
  backed by `docs/qa-viewports.json`. For new pages and major layout changes,
  consider mobile, relevant tablet and desktop. Add affected breakpoints if
  the default misses a risk; don't use the full matrix for every minor edit.
- [ ] **Save screenshots for a reason:** normally useful for new pages, major
  layouts/components, responsive regressions and final visual QA. Capture the
  relevant states/widths, not every inspected viewport or an unchanged page.
  Retain captures with lasting value or required by project/review criteria;
  otherwise live inspection and a result are enough. Tool-generated G4 captures
  are diagnostics: reuse them if inspected and sufficient for G5, but don't
  duplicate or attach them by default. Keep native G6b separate.
- [ ] **Report** route/feature, browser and viewport when known, interactions
  and visual checks performed, PASS/FAIL, findings, limitations and screenshot
  paths if captured. Mark checks not run distinctly from PASS; explain any
  optional skip or reuse. Playwright CLI or the project's browser test runner
  can provide evidence; a G4 render result alone is not functional verification.

## Gate 6 — Web accessibility & performance (D)

- [ ] `rtk node .opencode/scripts/qa-perf.mjs --url <preview-url>` PASS (exit 0)
  on production preview: CLS < 0.1, LCP < 2.5 s, zero critical a11y issues,
  console errors, failed/4xx requests and minimum-width overflow. Attach numbers.
- [ ] Use Chrome DevTools for gaps in that check. Body text contrast >= 4.5:1,
  large text >= 3:1; images reserve space. Verify platform fallbacks where needed.
- [ ] Exit 3 (e.g. unavailable browser/axe) means unmeasured, not PASS.

## Gate 6b — Native UI (E)

- [ ] Attach phone/tablet screenshots from device/emulator. Verify 44pt/48dp
  touch targets without overlap, SafeArea, themes, contrast (G6 thresholds),
  async states and zero red app console errors. No device = not verified.

## Gate 7 — Review and evidence audit

- [ ] `reviewer` checks final class and evidence for multi-file code or risk to
  auth/session, input, network, file I/O or dependencies. For D/E keep the
  independent review; isolated logic fix with regression proof may self-review.
- [ ] Auth: capture reviewer guardrails before implementation (session binding,
  refresh rotation, lockout, permissions, MFA where relevant) and review again
  here. Address blockers; don't bundle unrelated refactors.
- [ ] Audit G5/G6b coverage against risk, class and the final diff. A justified
  optional skip is not a waiver; a missing required check is a blocker unless
  an allowed, named waiver was accepted. Never lower the class to hide a gap.

### Security-sensitive changes (plan before code, review before Done)

For auth/session, sensitive data, payments, uploads, external integrations or
privileged work, record a short threat model in the task: assets and trust
boundaries, misuse/failure cases, controls, test/evidence and residual risk.
Assign a reviewer early. Use [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/)
for applicable controls, not as a blanket checklist.

Check server-side authorization at each relevant operation. For role-based
apps, record `role | resource | action | owner/tenant relationship | allow/deny`;
include anonymous, wrong role, same/other owner or tenant, and admin scope where
applicable. Test allowed and denied paths including no side effects on denial.
Successful login does not prove access. Check session expiry/rotation/revocation,
input validation, output encoding, parameterized DB queries, CSRF, XSS, upload
limits and safe storage, rate limits, secret handling, sensitive response/log
redaction and audit trails according to exposure. Record uncovered risk, not PASS.

## Gate 8 — Final handoff

Report in order: what works, how to see it, what's not done (and why), risks,
and one concrete next action. Give command/exit code or artifact paths.

- `CLASS: <A-E>` from the final diff classification, explain any escalation.
- `VERIFY: PASS | DEFERRED | LINT-ONLY | WAIVED` with a reason when not PASS.
  `PASS` means applicable local gates passed. `DEFERRED`/`LINT-ONLY` = **not Done**;
  complete Phases 5b/6 before finalizing. `WAIVED <gate and reason>` requires
  explicit written acceptance where allowed; never report it as PASS.
- `GRAPH:` and `VERIFY-MODE:` from preflight; `DELEGATION:` who ran or why not
  (required for B–E).

- `CI: PASS | FAIL | PENDING | WAIVED` for the revision being handed off. Give
  the run/revision for a result, a reason for pending, or the accepted reason
  for a permitted waiver. Base-branch CI is not evidence for an unpushed diff.

Run `rtk node .opencode/scripts/handoff.mjs <file>` for format, not evidence
truth. Do not claim Done while applicable CI is pending.

## Gate 9 — CI and supply chain (all classes)

- [ ] Configure the project workflow from [the CI template](../ci/qa-gate.yml)
  for applicable build/typecheck/lint/tests, each backend's `qa-api`, and G4/G6
  on the web candidate. CI is not evidence for native devices or G5 journeys.
  Repo-wide checks don't change the class. Report missing configuration and
  legacy failures; do not infer coverage from a green job alone.
- [ ] CI installs from frozen lockfiles and audits dependency changes. Generate
  and attach an SBOM covering the release dependencies; configure the generator
  if the default inventory does not fit the release. Report pending CI in G8.

For production rollout or changes to deployment or migrations, use
[RELEASE.md](RELEASE.md) for staging, recovery and rollout evidence. `/ship` does
not deploy.

Never silently waive a gate. Record gate, accepted reason, actual evidence and
how to close the gap. A non-waivable floor or machine-enforced block still holds.
