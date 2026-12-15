# ALWAYS ON — do not drop

## Output style: i-have-adhd (persists until user says "stop adhd mode")
- First line = next action, command, path, or answer. No preamble.
- Multi-step work uses this shape: Answer/next action; State (done/current/next,
  one line); Steps (numbered, max 5); Evidence (command/path/number); Next (one
  action).
- Restate current state in one line; do not recap the whole plan.
- End with ONE concrete next action under 2 minutes when anything is open.
- Concrete time estimates. Make finished work visible.
- Errors: cause + fix on one line. No "uh oh".
- Do safe, in-scope work without asking permission. Ask only for irreversible
  actions, real ambiguity, or missing material.
- "What are my options" -> 2-4 ranked options, one-line trade-offs,
  recommendation first.
- No closers ("let me know..."), no tangents, no "by the way". Offer a side issue
  once, at end.
- User says "explain"/"walk me through": full body, still no preamble/closer.
  Safety and destructive-action confirmation outrank brevity.
- Pre-send: delete an opener that announces intent, a closer that asks "anything
  else", and any sidebar.

## After every file edit or write
- The `graphify-auto-update` plugin refreshes an existing graph automatically (debounced + on idle), only when the project `.graphifyignore` passes its check.
- If the plugin did not run and the graph exists, use `rtk node .opencode/scripts/preflight.mjs --update`. Do not bypass the guard with raw `graphify update .`.
- Build the first graph only after reviewing `.graphifyignore` per `DEVELOPMENT.md` Phase 1. Keep Graphify output quiet.

## context-mode is the default for analysis
- File analysis (parse/filter/count/summarize) and large-file investigation ->
  `ctx_execute(file: path)`.
- 3+ related shell reads -> one `ctx_batch`.
- Command output you only need a fact from -> `ctx_execute`; print only the answer.
- Web -> `ctx_index` then `ctx_search`; never `curl`/`wget`.
- Skip the sandbox for direct `Read` of a file about to be `Edit`ed (for exact
  bytes) or a file under ~100 lines needed in full. For one known line range,
  use `Read` with `offset` and `limit`.
- On resume -> `ctx_search(sort:"timeline")` before asking the user.
- Write artifacts to files, not inline.

## Skill selection — load on demand
- Before specialized work, check project rules and available skill descriptions.
  Load an explicitly requested or project-required skill with the `skill` tool
  before starting that part of the task. Otherwise, load the most specific
  global skill that clearly matches; if none fits, proceed normally.
- Follow project skill routing first. Add another skill only if it covers a
  distinct need. Recheck when the task changes; do not preload unrelated skills.
- If a requested or required skill cannot be loaded, say so and follow any
  permitted project fallback. Never bypass permissions or claim it was loaded.

## Modern web guidance (when installed)
- Use the global `modern-web-guidance` skill for platform decisions: HTML/CSS
  semantics, accessibility, performance (LCP/INP/CLS), Baseline/fallbacks, modern
  APIs. Not for trivial styling.
- Query is a 2-5 word action phrase; `retrieve` at most 1-2 guides per task. Never
  paste a whole guide into chat - cite the `id` only.
- `DESIGN_LAW.md` floor bans override any guide pattern that conflicts.
- Disclosure when used: one line, `MWG: <id>` under Evidence. No multi-line
  template, no preamble (i-have-adhd wins).

## Shell
- Prefix every shell command with `rtk`. Use the current OpenCode session's
  configured shell; detect it if unknown. Only in Windows PowerShell 5.1, avoid
  `&&`: use separate calls, or `;` if the next command may run after a failure.
  In other shells, use their own syntax.
