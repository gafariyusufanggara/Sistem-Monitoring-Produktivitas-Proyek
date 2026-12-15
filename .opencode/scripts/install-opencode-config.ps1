# install-opencode-config.ps1 - the plug-and-play bootstrap patch.
#
# Purpose: patch opencode.json idempotently: backup first,
# never duplicate a key, never overwrite a correct config.
# context-mode ships as a plugin (npm i -g context-mode), NOT an MCP server.
# Primary agent ctx_* load is proven; subagent ctx_* inheritance is best-effort.
# After running, restart OpenCode, then test ctx_* in the primary session.
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File install-opencode-config.ps1 -Project "C:\path\to\project"
#   powershell -NoProfile -ExecutionPolicy Bypass -File install-opencode-config.ps1 -Project "C:\path\to\project" -DryRun
#   powershell -NoProfile -ExecutionPolicy Bypass -File install-opencode-config.ps1 -Project "C:\path\to\project" -Config "C:\custom\opencode.jsonc"
#
# Exit: 0 = patched or already correct. 1 = config parse error / missing tooling.
# ASCII only.
param(
  [string]$Project = '',
  [string]$Config = '',
  [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function Ok($m)   { Write-Host "[OK]   $m" -ForegroundColor Green }
function Info($m) { Write-Host "       $m" -ForegroundColor DarkGray }
function Warn($m) { Write-Host "[WARN] $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "[FAIL] $m" -ForegroundColor Red }

function Get-ProjectRoot {
  param([string]$Path)
  if ($Path -and (Test-Path $Path)) { return (Resolve-Path $Path).Path }
  return (Get-Location).Path
}

function Get-ConfigPath {
  param([string]$Override, [string]$Proj)
  if ($Override) { return $Override }
  $userHome = $env:USERPROFILE
  if (-not $userHome) { $userHome = $HOME }
  if (-not $userHome) { $userHome = [Environment]::GetFolderPath('UserProfile') }
  # IMPORTANT: OpenCode loads "plugins" from opencode.json, not opencode.jsonc.
  # If both exist in a folder, the JSON file wins for the plugin array.
  # So the preferred target is opencode.json (the file plugins actually live in).
  # JSONC is only used when JSON does not exist.
  $candidates = @(
    (Join-Path $userHome '.config\opencode\opencode.json'),
    (Join-Path $userHome '.config\opencode\opencode.jsonc'),
    (Join-Path $Proj 'opencode.json'),
    (Join-Path $Proj 'opencode.jsonc')
  )
  foreach ($p in $candidates) { if ($p -and (Test-Path $p)) { return $p } }
  return (Join-Path $userHome '.config\opencode\opencode.json')
}

function Read-JsonSafe {
  param([string]$Path)
  if (-not (Test-Path $Path)) { return $null }
  $raw = Get-Content $Path -Raw
  # Strip comments and trailing commas for compat with JSONC (very small parser).
  $stripped = $raw -replace '(?m)^\s*//.*$','' -replace '(?m)^\s*/\*.*?\*/','' `
                     -replace ',\s*([}\]])', '$1'
  try { return ($stripped | ConvertFrom-Json) } catch {
    Write-Host "[FAIL] $Path is not parseable JSON/JSONC: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
  }
}

function Test-ApiOk {
  param([string]$Cmd)
  if (-not (Get-Command $Cmd -ErrorAction SilentlyContinue)) { return $false }
  return $true
}

$proj = Get-ProjectRoot -Path $Project
$cfgPath = Get-ConfigPath -Override $Config -Proj $proj

Write-Host "  install-opencode-config" -ForegroundColor Cyan
Write-Host "  project : $proj"
Write-Host "  config  : $cfgPath"
if ($DryRun) { Info 'dry-run: no files written' }

# ---- prerequisite: context-mode plugin present on this machine ----------------
$ctxDir = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\context-mode'
$pluginPresent = $false
foreach ($p in @(
  "$env:USERPROFILE\.config\opencode\opencode.jsonc",
  "$env:USERPROFILE\.config\opencode\opencode.json",
  (Join-Path $proj 'opencode.jsonc'),
  (Join-Path $proj 'opencode.json')
)) {
  if (Test-Path $p) {
    $r = Get-Content $p -Raw
    if ($r -match 'context-mode') { $pluginPresent = $true }
  }
}
if ($pluginPresent -or (Test-ApiOk 'ctx') -or (Test-ApiOk 'ctx_execute')) {
  Ok 'context-mode plugin reference found in config (tool inheritance check below)'
} else {
  Warn 'context-mode plugin not found yet.'
  Info '  Run bootstrap-windows.ps1 first (installs rtk, rg, context-mode),'
  Info '  then re-run install-opencode-config.ps1. Patching plugin config anyway.'
}

# ---- phase 1: load or create config -----------------------------------------
$cfg = Read-JsonSafe -Path $cfgPath
$created = $false
$dirty = $false
if (-not $cfg) {
  $cfg = [pscustomobject]@{}
  $created = $true
  $dirty = $true
  Info "no config at $cfgPath - creating starter"
}

# ---- phase 2: plugins array + mcp cleanup ---------------------------------
# context-mode ships as a plugin, not an MCP server. It must be listed in
# "plugins" so the plugin loader registers ctx_* tools in the primary session.
# Subagent inheritance is best-effort. It is NOT an entry under mcp.servers.
if (-not $cfg.plugins) {
  if (-not $DryRun) { $cfg | Add-Member -NotePropertyName 'plugins' -NotePropertyValue @() -Force }
  $dirty = $true
}
if ($cfg.plugins -is [string]) {
  if (-not $DryRun) { $cfg.plugins = @($cfg.plugins) }
  $dirty = $true
}
$hasPlugin = $false
foreach ($p in $cfg.plugins) { if ($p -eq 'context-mode') { $hasPlugin = $true } }
if ($hasPlugin) {
  Ok 'plugins already includes context-mode'
} else {
  if (-not $DryRun) { $cfg.plugins += 'context-mode' }
  $dirty = $true
  Ok 'plugins + context-mode'
}
# cleanup: remove a wrong mcp.servers.context-mode entry and the invented allowSubagents.
if ($cfg.mcp -and $cfg.mcp.servers -and $cfg.mcp.servers.'context-mode') {
  if (-not $DryRun) { $cfg.mcp.servers.PSObject.Properties.Remove('context-mode') }
  $dirty = $true
  Ok 'removed wrong mcp.servers.context-mode (context-mode is a plugin, not an MCP server)'
}
if ($cfg.mcp -and $cfg.mcp.allowSubagents) {
  if (-not $DryRun) { $cfg.mcp.PSObject.Properties.Remove('allowSubagents') }
  $dirty = $true
  Ok 'removed invented mcp.allowSubagents (not an OpenCode field)'
}
# cleanup: an empty mcp.servers object is legal but noisy; drop it so the file
# does not read like an MCP-server config for context-mode.
if ($cfg.mcp -and $cfg.mcp.servers -and ($cfg.mcp.servers.PSObject.Properties.Count -eq 0)) {
  if (-not $DryRun) { $cfg.mcp.PSObject.Properties.Remove('servers') }
  $dirty = $true
  Ok 'removed empty mcp.servers (keeps config honest: context-mode is a plugin)'
}

# dedup guard: if a sibling opencode.json and opencode.jsonc both exist,
# opencode.json wins for the plugins array, so the JSON must hold the entry.
# (This script patches $cfgPath only. After running, wipe a stray
# `plugins: []` from the other file if it exists.)
$otherCfg = $cfgPath -replace '\.jsonc$','.json'
if ($otherCfg -ne $cfgPath -and (Test-Path $otherCfg)) {
  $otherRaw = Get-Content $otherCfg -Raw
  $otherJson = $otherRaw | ConvertFrom-Json
  if ($otherJson.plugins -is [System.Array] -and $otherJson.plugins.Count -eq 0) {
    if (-not $DryRun) {
      $otherBak = $otherCfg + '.bak.' + (Get-Date -Format 'yyyyMMddHHmmss')
      Copy-Item $otherCfg $otherBak -Force
      $otherJson.plugins = @('context-mode')
      [System.IO.File]::WriteAllText($otherCfg, ($otherJson | ConvertTo-Json -Depth 12), [System.Text.UTF8Encoding]::new($false))
      Ok "backup -> $otherBak"
    }
    Ok "sibling $otherCfg had empty plugins -> set to ['context-mode']"
  } elseif ($otherJson.plugins -match 'context-mode') {
    Ok "sibling $otherCfg already lists context-mode"
  }
}

$subagents = @('planner','explore','reviewer','ui-designer')
if (-not $cfg.agents) {
  $cfg | Add-Member -NotePropertyName 'agents' -NotePropertyValue ([pscustomobject]@{}) -Force
  $dirty = $true
}

foreach ($name in $subagents) {
  $agent = $cfg.agents.$name
  if (-not $agent) {
    if (-not $DryRun) {
      $cfg.agents | Add-Member -NotePropertyName $name -NotePropertyValue ([pscustomobject]@{
        permissions = @([pscustomobject]@{ action = 'ctx_*'; resource = '*'; effect = 'allow' })
      }) -Force
    }
    $dirty = $true
    Ok "agents.$name created with ctx_* allow"
    continue
  }
  if ($agent.permission -and $agent.permission.bash -and $agent.permission.bash.PSObject.Properties['ctx_*']) {
    if (-not $DryRun) { $agent.permission.bash.PSObject.Properties.Remove('ctx_*') }
    $dirty = $true
    Ok "agents.$name removed stale permission.bash.ctx_* (shell permission, not a tool rule)"
  }
  if (-not $agent.permissions) {
    if (-not $DryRun) {
      $agent | Add-Member -NotePropertyName 'permissions' -NotePropertyValue @() -Force
    }
    $dirty = $true
  }
  $perms = @($agent.permissions)
  $changed = $false
  $next = @()
  $hasCtx = $false
  foreach ($p in $perms) {
    if ($p.action -eq 'context-mode_*') { $changed = $true; continue }
    if ($p.action -eq 'ctx_*') {
      if ($hasCtx) { $changed = $true; continue }
      $hasCtx = $true
      if ($p.resource -ne '*' -or $p.effect -ne 'allow') {
        if (-not $DryRun) {
          if ($p.PSObject.Properties['resource']) { $p.resource = '*' }
          else { $p | Add-Member -NotePropertyName 'resource' -NotePropertyValue '*' -Force }
          if ($p.PSObject.Properties['effect']) { $p.effect = 'allow' }
          else { $p | Add-Member -NotePropertyName 'effect' -NotePropertyValue 'allow' -Force }
        }
        $changed = $true
      }
    }
    $next += $p
  }
  if (-not $hasCtx) {
    $next += [pscustomobject]@{ action = 'ctx_*'; resource = '*'; effect = 'allow' }
    $changed = $true
  }
  if ($changed) {
    if (-not $DryRun) { $agent.permissions = $next }
    $dirty = $true
    Ok "agents.$name permissions set to allow ctx_*"
  } else {
    Ok "agents.$name permissions already allow ctx_*"
  }
}

# ---- phase 4: write ----------------------------------------------------------
if ($DryRun) {
  Info "dry-run: would write config above (changed: $dirty)"
  Ok 'dry-run complete'
} elseif (-not $dirty) {
  Ok 'config already correct; no write'
} else {
  if (-not $created) {
    $bak = $cfgPath + '.bak.' + (Get-Date -Format 'yyyyMMddHHmmss')
    Copy-Item $cfgPath $bak -Force
    Ok "backup -> $bak"
  }
  $json = $cfg | ConvertTo-Json -Depth 12
  [System.IO.File]::WriteAllText($cfgPath, $json, [System.Text.UTF8Encoding]::new($false))
  Ok "written: $cfgPath"
}

Write-Host ''
Write-Host '  Next: restart OpenCode. Primary ctx_* should work.' -ForegroundColor Cyan
Write-Host '  Subagents may still report CTX: UNAVAILABLE - fallback is supported.' -ForegroundColor Cyan
exit 0
