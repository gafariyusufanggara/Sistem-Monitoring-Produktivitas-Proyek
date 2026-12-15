# Stack — Backend testing strategy (any server-side stack)

The UI gates (G4/G5/G6) cannot see a server. A backend needs its own evidence,
and "the API works" must be an exit code, not an assertion. This file is the
shared contract; the stack file (node-api / python / go / rust) supplies the
exact commands.

## The one-command gate

`node .opencode/scripts/qa-api.mjs --dir <backend-dir>` runs the mechanical checks
for [G3b](../QUALITY_GATE.md#gate-3b--backend-api--db-serverschema-changes). It:

1. runs the project's tests and requires **0 failures, > 0 tests**;
2. requires a successful coverage command and enforces the coverage floor on
   **lines**, or Go **statements** when line coverage is not reported;
3. boots the **real HTTP server** on an ephemeral port and checks each declared
   smoke status over a real socket, without following redirects;
4. scans shipped source for likely **hardcoded secrets** (test fixtures are skipped).
   This is a heuristic, not a full secret audit. Findings show file and line only;
   runner logs and smoke URLs are not echoed or recorded.

It is **polyglot**: `framework` in the config (`node` | `python` | `go` | `rust`)
selects the default test/coverage commands and parser. Rust has no built-in
coverage command, so its config must name an existing runner such as
`cargo llvm-cov`. A missing Rust coverage command is incomplete; an unsuccessful
coverage run or missing coverage report fails the check.

Exit `0` is PASS, `1` is a failed check, `2` is an invalid or missing config,
and `3` is incomplete evidence (e.g. unavailable test runner, server not ready,
HTTP request or scan read failure, changed source, or status write failure).
The gate replaces any prior status and must save
`.opencode/api-status/<backend>.json` before reporting PASS. The report binds
results to the backend `srcHash` compared before and after the checks. The
pre-commit hook uses this hash to reject stale passing evidence.

Supported coverage formats on stdout:

| Runner | Value checked |
|---|---|
| `node --test --experimental-test-coverage` (TAP/spec) | `all files` row, `line %` column |
| Jest/Vitest Istanbul-style `text` or `text-summary` | `All files` row, `% Lines` column, or `Lines : …%` summary for Node |
| `pytest-cov --cov-report=term` / `term-missing` (line mode) | Line-only `TOTAL` row (`Stmts`, `Miss`, `Cover`); branch-aggregate totals are not supported |
| Default `cargo llvm-cov` stdout or an equivalent `llvm-cov report` table | `TOTAL` row, `Cover` column immediately after `Lines` and `Missed Lines` |
| `go test -cover ./...` | Lowest reported package `coverage: …% of statements` when no line report is present |

Use a supported text reporter or adapt your runner's stdout. A statement or
region total is not line evidence. The report records `coverageMetric` as
`line` or `statement` so Go's fallback is not mistaken for line coverage.

The built-in coverage command also provides test evidence when both checks
use their defaults, including when those commands are written out in config.
An identical resolved command configured for both checks runs once; it must
report both test counts and coverage. Distinct custom commands still run
independently. Reuse never crosses gate runs.

## Required build output: `qa-api.config.json` (do not skip)

The moment a backend exists, it **must** carry a `qa-api.config.json` in its
root. This is not optional and not a later chore: without it `qa-api` cannot
boot the server, G3b cannot pass, and the pre-commit hook cannot protect the
backend. Treat it as a build output of the backend, like `package.json`.

Rules the agent must follow:
- Create it in the **same change** that adds the server/route/schema.
- `framework` is `node` (default), `python`, `go` or `rust`. Match the runner
  and coverage output to the parser; Rust needs an explicit coverage command.
- `coverageMin` sets the coverage floor for this backend as a percentage. Omit
  it to use the default shown in [G3b](../QUALITY_GATE.md#gate-3b--backend-api--db-serverschema-changes).
  Follow G3b's threshold and exception policy when setting this value.
- `start` is the exact command that boots the server; use `${PORT}` where the
  port goes (the gate substitutes a free one). `readyPath` is a local URL path
  that returns a status below 500 once the server is up.
- `smoke` is a nonempty array. Include at least one 200 happy path, one 400
  invalid input, and one 404 unknown resource. Each row has a local `path`
  starting with `/` and an integer `expect`; `method` defaults to `GET`. Use
  `body` for JSON input on methods that accept it. The gate checks status codes,
  not response bodies, side effects, or the meaning of a route.
- Set `hasAuth: true` when the API has auth; the gate then requires a 401 row.
  Point that row at a real protected route without credentials. For an API with
  no auth, set `hasAuth: false`, remove the sample 401 row, and say so in the
  handoff. Legacy configs may omit `hasAuth`; the gate still checks every
  declared row but does not infer whether the API has auth.
- Keep it in sync: a new route or a changed start command updates this file
  in the same commit, or the smoke silently tests a stale surface.

Starter (copy, then adjust):

`qa-api.config.json` lives in the backend dir:

Node (default):

```json
{
  "framework": "node",
  "start": ["node", "src/index.mjs"],
  "readyPath": "/api/products",
  "coverageMin": 70,
  "hasAuth": true,
  "smoke": [
    { "method": "GET", "path": "/api/products", "expect": 200 },
    { "method": "POST", "path": "/api/products", "body": {}, "expect": 400 },
    { "method": "GET", "path": "/api/products/nope", "expect": 404 },
    { "method": "GET", "path": "/api/admin/products", "expect": 401 }
  ]
}
```

Python (FastAPI / Flask / Django):

```json
{
  "framework": "python",
  "test": ["python", "-m", "pytest"],
  "coverage": ["python", "-m", "pytest", "--cov=app", "--cov-report=term"],
  "start": ["python", "-m", "uvicorn", "server:app", "--port", "${PORT}"],
  "readyPath": "/health",
  "coverageMin": 70,
  "hasAuth": true,
  "smoke": [
    { "method": "GET", "path": "/api/items", "expect": 200 },
    { "method": "POST", "path": "/api/items", "body": {}, "expect": 400 },
    { "method": "GET", "path": "/api/items/nope", "expect": 404 },
    { "method": "GET", "path": "/api/admin/items", "expect": 401 }
  ]
}
```

Go:

```json
{
  "framework": "go",
  "test": ["go", "test", "./..."],
  "coverage": ["go", "test", "-cover", "./..."],
  "start": ["go", "run", "./cmd/server"],
  "readyPath": "/health",
  "coverageMin": 70,
  "hasAuth": true,
  "smoke": [
    { "method": "GET", "path": "/api/items", "expect": 200 },
    { "method": "POST", "path": "/api/items", "body": {}, "expect": 400 },
    { "method": "GET", "path": "/api/items/nope", "expect": 404 },
    { "method": "GET", "path": "/api/admin/items", "expect": 401 }
  ]
}
```

Rust requires an explicit coverage runner because Cargo does not ship one. Use
the project's existing `cargo llvm-cov` or equivalent command; missing coverage
is INCOMPLETE, never a pass:

```json
{
  "framework": "rust",
  "test": ["cargo", "test"],
  "coverage": ["cargo", "llvm-cov"],
  "start": ["cargo", "run", "--bin", "server"],
  "readyPath": "/health",
  "coverageMin": 70,
  "hasAuth": true,
  "smoke": [
    { "method": "GET", "path": "/api/items", "expect": 200 },
    { "method": "POST", "path": "/api/items", "body": {}, "expect": 400 },
    { "method": "GET", "path": "/api/items/nope", "expect": 404 },
    { "method": "GET", "path": "/api/admin/items", "expect": 401 }
  ]
}
```

A throwaway `DB_PATH` is passed to the server only when `start`/`env` references
`${DB_PATH}` — an app with its own data dir is left alone.

## What a backend change must prove (G2 + G3)

- [ ] Build / typecheck / lint pass (stack file **Verify**).
- [ ] **Unit tests** for pure logic (validation, totals, state transitions).
- [ ] **Integration/contract tests** hit real HTTP and storage, not mocks of your
      handler. Keep smoke status checks, but assert response schema, error shape,
      persistence/side effects and no writes on rejection. Validate body, query,
      path and relevant headers at the boundary; agree on status semantics and
      error shape before callers. Check pagination bounds and stable ordering,
      supported filters/sort fields, and empty/final pages when applicable.
- [ ] Cover success, malformed input (400), missing resources (404), absent or
      expired/invalid sessions (401), denied authenticated access (403 or the
      documented non-disclosure response), invalid transitions/domain rules,
      transaction rollback and dependency failures. Verify retry/idempotency and
      ambiguous outcomes when relevant. Recompute sensitive totals on the server.
- [ ] **Coverage** meets the TRD target on business logic; name the measured
      metric (lines or Go's statement fallback).
- [ ] **Migration** applies cleanly to an empty DB and is reversible (see below).
- [ ] No hardcoded secret; config read from env/settings.

## Database & migrations

- One migration per change; never edit an applied migration. A schema change
  ships an up and down migration. If the stack cannot express down-migrations,
  ship a written rollback plan instead; saying "forward-only" without recovery
  steps is not enough.
- A schema change ships with the migration, any seed update, and tests for new
  constraints (CHECK, FK, unique); enforce referential integrity in storage.
  Use transactions for multi-write invariants; test correctness under races,
  duplicate delivery and retries where behavior depends on them.
- Apply migrations to a fresh DB in tests, then run the suite. Configure the
  project runner/server to use an isolated throwaway DB and fail when migration
  setup fails; `qa-api` does not provision or migrate it for you.
- The approved data-model contract owns intended tables, relationships and
  constraints. Use `docs/BACKEND_SCHEMA.md` when separate, or the schema section
  of the approved project spec when combined. Migrations define what the
  database actually applies. Report a mismatch for review and update the agreed
  contract and migrations together; do not silently pick one side. See
  [document ownership](../CONTEXT.md#3b-source-of-truth--read-in-this-order).

### Engine note (honest)

The reference implementation built while validating this template runs on
**`node:sqlite` (built-in, Node ≥ 22.5)** as a *runnable stand-in* for the documented
**PostgreSQL 16**. SQLite exercises the same HTTP + SQL + constraint logic without
requiring a Postgres server or Docker. It is not a Postgres substitute for
production: no real connection pooling, `ILIKE` vs `LIKE`, enum types, or
`timestamptz`. When the real stack is available, swap the driver and re-run
`qa-api` against Postgres; the gate contract is unchanged.

## Supply chain

Run before shipping when dependencies changed (Gate 2):

- `npm audit --audit-level=high` / `pnpm audit --audit-level high`
- `pip-audit` (Python), `govulncheck ./...` (Go), `cargo audit` (Rust)
- No new dependency for a few lines of code; if added, it is pinned and audited.
