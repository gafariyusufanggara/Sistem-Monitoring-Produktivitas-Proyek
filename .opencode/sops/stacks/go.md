# Stack — Go

## Verify (phase 5)

| Lint | Typecheck | Test | Build |
|---|---|---|---|
| `rtk go vet ./...` | built in | `rtk go test ./...` | `rtk go build ./...` |

A missing tool is a gap, not a pass: record `N/A <check>: <reason>`.

## One-command backend gate

A Go HTTP service is a backend: it carries `qa-api.config.json` in its root from
the first commit (starter: `stacks/_backend.md`). Run
`node .opencode/scripts/qa-api.mjs --dir <backend-dir>`; coverage comes from
`go test -cover`.

## Scaffold (greenfield only)

- **Never hand-roll a project skeleton.** Scaffold with the official CLI: `go mod init <module>` + the framework's official generator (e.g. `go create` for Fiber, `air init`). The CLI produces the canonical base layout.

## Anti-slop

- Return errors; never panic on request-path input.
- Validate at the boundary. No secrets in logs.
- Match the existing package layout and error-wrapping style.
- No new dependency for a small utility; write the few lines.
