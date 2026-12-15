# OpenCode SOP — plug-and-play bootstrap (patch your opencode.json once)

> **Goal:** after running this once, the primary agent registers the
> context-mode plugin so `ctx_*` works in the main session. Subagents try
> `ctx_*` first, but inheritance is best-effort (verified 2026-11-27: primary
> proven, subagent fallback Read/Grep/Glob).
>
> **You do NOT patch this file.** You run the script. It patches your
> `opencode.json` (JSONC only when JSON is absent) in an **idempotent** way:
> re-running never duplicates keys or breaks existing config.
>
> Script: `.opencode/scripts/install-opencode-config.ps1`
>
> ```powershell
> powershell -NoProfile -ExecutionPolicy Bypass -File .opencode\scripts\install-opencode-config.ps1 -Project "C:\path\to\project"
> # or check what it would do, without writing:
> powershell -NoProfile -ExecutionPolicy Bypass -File .opencode\scripts\install-opencode-config.ps1 -Project "C:\path\to\project" -DryRun
> ```

## What the script does (exactly)

1. **Plugin entry (not MCP server)** — ensure `plugins: ["context-mode"]` exists
   in `opencode.json` (preferred) or `opencode.jsonc` when JSON is absent
   (`%USERPROFILE%\.config\opencode\`). If both already exist, it does nothing.
   Package install is done by `bootstrap-windows.ps1` (first-opencode-use npm
   cache), not by this script — this script only warns if the plugin is missing.

2. **ctx_* allowlist per subagent** — for these 4 agents:
   - `planner`
   - `explore`
   - `reviewer`
   - `ui-designer`

   The script ensures this V2 rule:
   ```jsonc
   { "action": "ctx_*", "resource": "*", "effect": "allow" }
   ```
   `resource` and `effect` are required. It also removes the stale
   `permission.bash.ctx_*` form, which is a shell rule, not a tool rule.
   Tool inheritance into a subagent is still a runtime property of the plugin;
   when unavailable, use the fallback in `CONTEXT.md` (`CTX: UNAVAILABLE`,
   Read/Grep/Glob).

3. **Backup** — before any write: `opencode.jsonc.bak.<yyyyMMddHHmmss>` in same dir.
   Never overwrite without backup.

4. **Changelog** - prints `[OK] agents.reviewer permissions set to allow ctx_*`
   or `[OK] agents.reviewer permissions already allow ctx_*`.

## What it does NOT do

- Does NOT edit `.opencode/agents/*.md` permission blocks — those are the *mirror*
  source. The `opencode.json` is the runtime authority (JSONC only when JSON absent).
- Does NOT copy SOP files — that is `copy-to-project.ps1`.
- Does NOT change your model or auth.
- Does NOT install the context-mode package — that is `bootstrap-windows.ps1`.

## If context-mode plugin is not installed at all

Script detects absence and prints:
```
[WARN] context-mode plugin not found yet.
       Run bootstrap-windows.ps1 first (installs rtk, rg, context-mode),
       then re-run install-opencode-config.ps1.
```
It still writes valid config so the next bootstrap can install the plugin. It
never claims the runtime tools already exist.

## Manual equivalent (if you prefer not to run script)

Add to the file OpenCode reads at startup (`~/.config/opencode/opencode.jsonc`
or `<project>/opencode.jsonc`):

1. Plugin entry (context-mode ships as a plugin, not an MCP server):
   ```jsonc
   "plugins": ["context-mode"]
   ```
   (use whatever entry your machine already has; script normalizes only the flag)
2. Per agent (`planner`, `explore`, `reviewer`, `ui-designer`):
   ```jsonc
   "permissions": [
     { "action": "ctx_*", "resource": "*", "effect": "allow" }
   ]
   ```

## Verify after patch

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .opencode\scripts\install-opencode-config.ps1 -Project "C:\path" -DryRun
# expect: [OK] plugins already includes context-mode, [OK] agents.* permissions already allow ctx_*
```
Then restart OpenCode and test ctx_* in the PRIMARY session.
It should report `ctx_execute / ctx_batch` OK. Subagents fall back to
Read/Grep/Glob when ctx_* is unavailable — that is expected and supported.
