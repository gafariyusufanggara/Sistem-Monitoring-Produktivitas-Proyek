# SOP — Design Law (Anti-Slop)

Choose the archetype **per surface** before selecting a skill or layout. A
marketing homepage and the app it links to need not use the same structure.

| Archetype | Prioritize |
|---|---|
| Marketing / landing | Clear proposition, hero and primary action in the first viewport, concise editorial copy. |
| SaaS application | Navigation, onboarding and the current task; use existing components. |
| Admin dashboard | Scan status, filter and act; preserve useful table density. |
| ERP / enterprise | Efficient repeated work, permissions, keyboard paths and dense forms/tables. |
| Analytics / financial | Legible units, comparisons, time ranges, drill-down and meaningful density. |
| E-commerce | Product discovery, price/availability and purchase flow; use hero rules only on promotional surfaces. |
| Form-heavy | Labels, validation, recovery and sensible grouping; action placement follows the flow. |
| Mobile | Task order, touch targets, safe areas and device-appropriate navigation. |
| Documentation / knowledge | Search, navigation and readable prose measure; no promotional CTA required. |

Three layers: lower number wins when applicable. Universal expectations include
accessible controls, readable hierarchy, appropriate density, honest content,
and consistent typography, spacing, color and interaction. Web/CSS-specific
checks apply to web; native uses G6b rather than browser tooling.

- **Layer 1 — Hallmark Floor.** Non-waivable where applicable. Use the Hallmark
  page-composition flow for new expressive pages, not for task-led app screens.
- **Layer 2 — refactoring-ui.** Diagnostic rulebook (151 rules).
- **Layer 3 — design-taste / impeccable.** OKLCH colour, motion, interaction
  states, concrete bans.

For web, enforce the applicable floor with `qa-gate` and use the Layer 2
walk. Native applies platform-appropriate principles and follows G6b, not
`sloplint` or web/cascading style sheet checks. See [QUALITY_GATE.md](QUALITY_GATE.md).

## Layer 1 — Hallmark Floor (never waivable)

Copied in intent from `.opencode/skills/hallmark/SKILL.md`. Read that before
building a new page.

1. Every colour and font goes through a token at `:root` or a declared theme
   block. No literal colour or `font-family` past the token block.
2. Never `transition: all`. Never animate `width`, `height`, `top`, `left`.
3. Never one italic word inside a roman heading.
4. `overflow-x: clip` on `html` and `body`. Never `hidden`, never `100vw`.
5. Image grid tracks use `minmax(0, 1fr)`; display heads carry
   `overflow-wrap: break-word; min-width: 0`.
6. Every interactive element has `:focus-visible`, appearing instantly.
7. Every animation has a `prefers-reduced-motion: reduce` fallback; content is
   visible with scripting off.
8. Never an invented metric, testimonial, logo wall, or case-study count.
9. Never an eyebrow, and never a label in tracked capitals or small caps.
   Labels, captions, table heads, tags, nav links use the body face (or theme
   label face), one step smaller, sentence/lower case, untracked.
10. Never middle-dot-joined meta strings, arrows glued to link text, or
    decorative status dots.
11. Never a purple-to-blue gradient, a card inside a card, an emoji as an icon,
    or a hand-drawn browser/OS window.
12. Promotional hero only: headline, one sentence and primary action all
    visible at the G5 `fast` viewport without scrolling.
13. Promotional composition only: about 80 words per screen; hero copy is the
    headline, one sentence and actions. No cap on task-critical application data.
14. Promotional layout: cap and center the container at wide viewports. For
    apps and docs, constrain prose for readability; allow wide data regions.
15. First non-empty line of the CSS source carries the critique stamp.
16. For final web verification use `qa-gate`. Fix every `FAIL`; resolve every
    `REFLEX` or record an allowed exception.

## Layer 2 — refactoring-ui: detect before you judge

Prime directive: **an existing system always wins.** Translate rules into the
project's vocabulary; never silently migrate or overwrite.

Before judging, state: framework (SSR/SPA), Tailwind version (v4 `@theme` vs v3
config), existing tokens, component library, dark mode.

Walk the seven views in causal order — fixing hierarchy changes what counts as a
spacing problem:

```
hierarchy -> layout/spacing -> typography -> colour -> depth -> imagery -> finishing
```

One file per view in `.opencode/skills/refactoring-ui/references/`, plus
`13-audit-rubric.md` and `14-antipatterns.md`.

## Layer 3 — concrete bans (design-taste catalogue)

Match-and-refuse. Rewrite the element, do not decorate it.

| Ban | Instead |
|---|---|
| Side-stripe border (`border-left/right` > 1px accent) | full border, background tint, leading number/icon, or nothing |
| Gradient text (`background-clip: text` + gradient) | single solid colour; emphasise with weight or size |
| Glassmorphism as default | rare and purposeful, or nothing |
| Hero-metric template (big number + label + stats + gradient) | one idea, one screen, real content |
| Identical card grids (icon + heading + text) | vary structure, or use a list/table/prose |
| Tiny uppercase tracked eyebrow | untracked sentence-case label, or no kicker |
| `01 / 02 / 03` above every section | numbers only for a real sequence |
| Ghost card (`1px border` + blur >= 16px) | solid border, or shadow; pick one |
| `border-radius: 32px+` on cards/sections/inputs | 12-16px on cards; pill only for pills |
| Hand-drawn/sketchy SVG illustration | real photography, or clean geometry |
| `repeating-linear-gradient` stripes | flat surface or image |
| "X theater" / "not just X, it's Y" copy | plain claim with a specific fact |
| Em dash mid-sentence in UI copy | comma, colon, period, or two sentences |

## Verification (mandatory before claiming done)

For implementation, the Phase 4 checkpoint in `DEVELOPMENT.md` controls
when final QA runs, including any render sweep prescribed by a UI skill.
An explicit audit follows its own workflow.

### Static + render lint

```bash
rtk node .opencode/scripts/qa-gate.mjs <file-or-dir>
rtk node .opencode/scripts/qa-gate.mjs <ui-dir> --url <preview-url>
```

G4 uses `qa-gate`'s built-in app scope and render tier and writes
`.opencode/gate-status.json`. Add `--no-status` for diagnostic runs, including
`/ui-audit`, so they do not overwrite release evidence. Do not use raw
`sloplint` except to debug the linter.

- Exit `0`: clean within the measured scope.
- Exit `1`: findings. Fix every `FAIL`; resolve every `REFLEX` or record an
  allowed CSS-stamp exception with evidence.
- Exit `2`: could not run. For a served UI, use `--url` against its preview.
- Exit `3`: render did not run; report it as unverified. Render needs
  `puppeteer-core` and Chrome. A static-only result does not satisfy G4 render
  or bypass machine enforcement.

Optional second opinion for exported HTML/CSS (only to resolve a finding):

```bash
rtk npx -y @gessobuild/anti-slop check <file-or-dir> --json
```

### Rendered inspection and screenshots

Follow the Phase 4 verification checkpoint; do not ask again. Use
[G5](QUALITY_GATE.md#gate-5--browser-and-visual-verification-web) to decide
whether to inspect the rendered UI, exercise a browser flow, or keep a
screenshot. This SOP overrides Hallmark's early hero-render timing and its
sweep's restriction on manual browser use: preview only when useful, and
exercise required interactions separately. A tracer or static check is not a
completed release sweep.

### Accessibility and performance

For applicable web G6, use `qa-perf` on the production preview and reuse valid
results. Use Chrome DevTools only for unresolved accessibility, performance or
runtime gaps and diagnosis; do not repeat a trace just to collect the same
metrics. Follow G6 for thresholds and report missing required evidence as
unmeasured.

## Rules of engagement

- Never invent content or images. Placeholder text is labelled, or the section is
  omitted.
- Give each surface a clear purpose. On promotional pages, use one idea per
  screen and a clear primary action; task-led screens may expose several
  operations when hierarchy and consequences are clear.
- Contrast: body >= 4.5:1, large text >= 3:1. Verify, do not estimate.
- Reduced motion is a requirement. Dark mode is implemented or declared out of
  scope; half-way is a defect.
- Do not redesign what the user did not ask to redesign. Match the existing
  system. Run Hallmark only for a new page/design the user asked for.
