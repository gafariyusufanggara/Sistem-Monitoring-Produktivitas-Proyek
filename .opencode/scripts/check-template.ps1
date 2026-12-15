# Smoke test for the SOP template itself.
# Usage: powershell -NoProfile -File .opencode\scripts\check-template.ps1
#        powershell -NoProfile -File .opencode\scripts\check-template.ps1 -SkipCopy -SkipAgents

param(
  [switch]$SkipCopy,
  [switch]$SkipAgents,
  [switch]$KeepTemp
)

$ErrorActionPreference = 'Stop'
$scriptsDir = $PSScriptRoot
$agentsDir = Split-Path -Parent $scriptsDir
$root = Split-Path -Parent $agentsDir
. (Join-Path $scriptsDir 'lib-jsonc.ps1')

$fail = 0
$warn = 0

function Ok($m)   { Write-Host "[OK]   $m" -ForegroundColor Green }
function Bad($m)  { Write-Host "[FAIL] $m" -ForegroundColor Red; $script:fail++ }
function Warn($m) { Write-Host "[WARN] $m" -ForegroundColor Yellow; $script:warn++ }

Write-Host "`n=== Layout ===" -ForegroundColor Cyan

$required = @(
  'AGENTS.md',
  '.gitignore',
  '.opencode/sops/DEVELOPMENT.md','.opencode/sops/DESIGN_LAW.md','.opencode/sops/QUALITY_GATE.md',
  '.opencode/sops/CONTEXT.md','.opencode/sops/STACKS.md',
  '.opencode/sops/context/TROUBLESHOOTING.md',
  '.opencode/sops/stacks/nextjs.md','.opencode/sops/stacks/vue.md','.opencode/sops/stacks/svelte.md',
  '.opencode/sops/stacks/astro.md','.opencode/sops/stacks/vite.md','.opencode/sops/stacks/python.md',
  '.opencode/sops/stacks/remix.md','.opencode/sops/stacks/angular.md','.opencode/sops/stacks/node-api.md',
  '.opencode/sops/stacks/react-native.md','.opencode/sops/stacks/flutter.md',
  '.opencode/sops/stacks/go.md','.opencode/sops/stacks/rust.md','.opencode/sops/stacks/_template.md',
  '.opencode/agents/develop.md','.opencode/agents/ui-designer.md','.opencode/agents/reviewer.md','.opencode/agents/planner.md','.opencode/agents/explore.md',
  '.opencode/sops/SUBAGENT_BRIEF.md',
  '.opencode/commands/stack.md','.opencode/commands/new-feature.md','.opencode/commands/build-ui.md',
  '.opencode/commands/ui-audit.md','.opencode/commands/ship.md','.opencode/commands/i-have-adhd.md',
  '.opencode/scripts/bootstrap-windows.ps1','.opencode/scripts/copy-to-project.ps1',
  '.opencode/scripts/install-skills.ps1','.opencode/scripts/lib-jsonc.ps1','.opencode/scripts/lib-global-skills.ps1',
  '.opencode/scripts/setup-menu.ps1',
  '.opencode/scripts/install-opencode-config.ps1',
  '.opencode/scripts/check-setup.ps1',
  '.opencode/scripts/qa-gate.mjs',
  '.opencode/scripts/lib-gate-hash.mjs',
  '.opencode/scripts/precommit-gate.mjs',
  '.opencode/scripts/install-git-hooks.ps1',
  '.opencode/scripts/eval-consistency.mjs',
  '.opencode/scripts/eval-score.mjs',
  '.opencode/scripts/qa-perf.mjs',
  '.opencode/scripts/qa-viewports.mjs',
  '.opencode/scripts/qa-api.mjs',
  '.opencode/scripts/vendor/axe.min.js',
  '.opencode/sops/stacks/_backend.md',
  '.opencode/sops/EVAL.md',
  '.opencode/sops/RELEASE.md',
  '.opencode/ci/qa-gate.yml',
  '.github/workflows/template-self-check.yml',
  '.opencode/skills/hallmark/SKILL.md','.opencode/skills/hallmark/scripts/sloplint.mjs',
  '.opencode/skills/refactoring-ui/SKILL.md','.opencode/skills/design-taste/SKILL.md',
  '.opencode/skills/i-have-adhd/SKILL.md','.opencode/skills/design-md/SKILL.md',
  '.opencode/instructions/ALWAYS-ON.md',
  '.opencode/plugins/graphify-auto-update.js',
  '.opencode/scripts/graphify-ignore.mjs',
  '.opencode/plugins/qa-gate-guard.js',
  '.opencode/global-skills/project-blueprint/SKILL.md',
  '.opencode/global-skills/project-blueprint/scripts/verify_blueprint.py',
  '.opencode/global-skills/modern-web-guidance/SKILL.md',
  '.opencode/global-skills/doc-coauthoring/SKILL.md'
)
foreach ($f in $required) {
  $p = Join-Path $root ($f -replace '/','\')
  if (Test-Path -LiteralPath $p -PathType Leaf) { Ok $f } else { Bad "missing: $f" }
}

$vibe = Join-Path $root '.opencode\skills\vibe'
if (Test-Path $vibe) { Warn 'vibe is still vendored; delete it' } else { Ok 'vibe absent' }

Write-Host "`n=== Frontmatter ===" -ForegroundColor Cyan

$agentFiles = Get-ChildItem (Join-Path $agentsDir 'agents') -File -Filter *.md
foreach ($f in $agentFiles) {
  $all = @(Get-Content $f.FullName)
  $close = -1
  for ($i = 1; $i -lt $all.Count; $i++) { if ($all[$i] -eq '---') { $close = $i; break } }
  $text = if ($close -gt 0) { $all[0..$close] -join "`n" } else { $all -join "`n" }
  $problems = @()
  if ($all.Count -eq 0 -or $all[0] -ne '---') { $problems += 'missing opening ---' }
  if ($close -lt 1) { $problems += 'missing closing ---' }
  if ($text -notmatch '(?m)^description:') { $problems += 'missing description' }
  if ($text -notmatch '(?m)^mode:') { $problems += 'missing mode' }
  if ($text -notmatch '(?m)^permissions:') { $problems += 'missing V2 permissions' }
  foreach ($legacy in @('temperature','permission','tools','disable','maxSteps')) {
    if ($text -match "(?m)^${legacy}:") { $problems += "legacy V1 field: $legacy" }
  }
  $lines = $text -split "`n"
  for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^\s*-\s*action:') {
      $end = $lines.Count - 1
      for ($j = $i + 1; $j -lt $lines.Count; $j++) {
        if ($lines[$j] -match '^\s*-\s*action:' -or $lines[$j] -eq '---') { $end = $j - 1; break }
      }
      $rule = $lines[$i..$end] -join "`n"
      if ($rule -notmatch '(?m)^\s+resource:') { $problems += "permission rule at line $($i + 1) missing resource" }
      if ($rule -notmatch '(?m)^\s+effect:') { $problems += "permission rule at line $($i + 1) missing effect" }
    }
  }
  if ($problems.Count -eq 0) { Ok "agent $($f.BaseName)" } else { Bad "agent $($f.BaseName): $($problems -join ', ')" }
}

$commandFiles = Get-ChildItem (Join-Path $agentsDir 'commands') -File -Filter *.md
foreach ($f in $commandFiles) {
  $all = @(Get-Content $f.FullName)
  $close = -1
  for ($i = 1; $i -lt $all.Count; $i++) { if ($all[$i] -eq '---') { $close = $i; break } }
  $text = if ($close -gt 0) { $all[0..$close] -join "`n" } else { $all -join "`n" }
  if ($all.Count -gt 0 -and $all[0] -eq '---' -and $close -gt 0 -and $text -match '(?m)^description:') {
    if ($text -match '(?m)^subtask:') { Bad "command $($f.BaseName): legacy subtask (use subagent)" }
    else { Ok "command $($f.BaseName)" }
  } else {
    Bad "command $($f.BaseName): frontmatter must be closed and contain description"
  }
}

Write-Host "`n=== JSONC parser ===" -ForegroundColor Cyan

$tmpJson = Join-Path ([System.IO.Path]::GetTempPath()) "sop-jsonc-$PID.jsonc"
try {
  @'
{
  // line comment
  "a": 1,
  /* block */
  "b": [1, 2,],
  "s": "a,}",
}
'@ | Set-Content -LiteralPath $tmpJson -Encoding ASCII

  $r = Read-JsonFile -Path $tmpJson
  if ($r.Ok -and $r.Value.a -eq 1 -and $r.Value.b.Count -eq 2 -and $r.Value.s -eq 'a,}') {
    Ok 'JSONC with comments and trailing commas parses'
  } else {
    Bad "JSONC parse failed: $($r.Error)"
  }

  '{ "a": }' | Set-Content -LiteralPath $tmpJson -Encoding ASCII
  $r2 = Read-JsonFile -Path $tmpJson
  if (-not $r2.Ok) { Ok 'invalid JSON is reported, not accepted' } else { Bad 'invalid JSON was accepted' }
} finally {
  if (Test-Path $tmpJson) { Remove-Item -LiteralPath $tmpJson -Force }
}

Write-Host "`n=== Config installer ===" -ForegroundColor Cyan

$installer = Join-Path $scriptsDir 'install-opencode-config.ps1'
$tmpConfigDir = Join-Path ([System.IO.Path]::GetTempPath()) "sop-config-$PID"
try {
  if (Test-Path $tmpConfigDir) { Remove-Item -LiteralPath $tmpConfigDir -Recurse -Force }
  New-Item -ItemType Directory -Path $tmpConfigDir | Out-Null
  $tmpConfig = Join-Path $tmpConfigDir 'opencode.json'
  '{"plugins":["context-mode"],"agents":{"planner":{"permissions":[{"action":"ctx_*","resource":"*","effect":"allow"},{"action":"ctx_*","resource":"*","effect":"allow"}]},"explore":{"permissions":[{"action":"ctx_*","resource":"*","effect":"allow"}]},"reviewer":{"permissions":[{"action":"ctx_*","resource":"*","effect":"allow"}]},"ui-designer":{"permissions":[{"action":"ctx_*","resource":"*","effect":"allow"}]}}}' | Set-Content -LiteralPath $tmpConfig -Encoding ASCII
  & powershell -NoProfile -ExecutionPolicy Bypass -File $installer -Project $tmpConfigDir -Config $tmpConfig | Out-Null
  if ($LASTEXITCODE -ne 0) { Bad "config installer first run exited $LASTEXITCODE" }
  $firstHash = (Get-FileHash $tmpConfig -Algorithm SHA256).Hash
  $firstBackups = @(Get-ChildItem "$tmpConfig.bak.*" -ErrorAction SilentlyContinue).Count
  & powershell -NoProfile -ExecutionPolicy Bypass -File $installer -Project $tmpConfigDir -Config $tmpConfig | Out-Null
  if ($LASTEXITCODE -ne 0) { Bad "config installer second run exited $LASTEXITCODE" }
  $secondHash = (Get-FileHash $tmpConfig -Algorithm SHA256).Hash
  $secondBackups = @(Get-ChildItem "$tmpConfig.bak.*" -ErrorAction SilentlyContinue).Count
  $installed = Get-Content $tmpConfig -Raw | ConvertFrom-Json
  $ctxRules = @($installed.agents.planner.permissions | Where-Object { $_.action -eq 'ctx_*' })
  if ($firstHash -eq $secondHash -and $firstBackups -eq 1 -and $secondBackups -eq 1) { Ok 'config installer is no-write idempotent' } else { Bad 'config installer rewrote or backed up an already-correct config' }
  if ($ctxRules.Count -eq 1 -and $ctxRules[0].resource -eq '*' -and $ctxRules[0].effect -eq 'allow') { Ok 'config installer deduplicates complete ctx_* rules' } else { Bad 'config installer left an invalid or duplicate ctx_* rule' }
} finally {
  if (Test-Path $tmpConfigDir) { Remove-Item -LiteralPath $tmpConfigDir -Recurse -Force }
}

Write-Host "`n=== Copy into a temp project ===" -ForegroundColor Cyan

if ($SkipCopy) {
  Warn 'skipped (-SkipCopy)'
} else {
  $tmpCopy = Join-Path ([System.IO.Path]::GetTempPath()) "sop-copy-$([guid]::NewGuid())"
  $tmpProj = Join-Path $tmpCopy 'project'
  $tmpHome = Join-Path $tmpCopy 'home'
  # The copier refreshes global AGENTS.md and removes stale global skills.
  # Redirect those writes to a fake home for all child calls in this test.
  $savedEnv = @{}
  $isolatedEnv = @{
    USERPROFILE = $tmpHome
    HOME = $tmpHome
    APPDATA = Join-Path $tmpHome 'AppData\Roaming'
    LOCALAPPDATA = Join-Path $tmpHome 'AppData\Local'
    XDG_CONFIG_HOME = Join-Path $tmpHome '.config'
  }
  $copier = Join-Path $scriptsDir 'copy-to-project.ps1'
  try {
    foreach ($name in $isolatedEnv.Keys) {
      $savedEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
      New-Item -ItemType Directory -Path $isolatedEnv[$name] -Force | Out-Null
      [Environment]::SetEnvironmentVariable($name, $isolatedEnv[$name], 'Process')
    }
    & powershell -NoProfile -ExecutionPolicy Bypass -File $copier -Destination $tmpProj | Out-Null
    if ($LASTEXITCODE -ne 0) {
      Bad "copy-to-project exited $LASTEXITCODE"
    } else {
      $expect = @(
        'AGENTS.md',
        '.opencode/sops/DEVELOPMENT.md',
        '.opencode/sops/RELEASE.md',
        '.opencode/agents/develop.md',
        '.opencode/commands/ship.md',
        '.opencode/skills/hallmark/scripts/sloplint.mjs',
        '.opencode/scripts/lib-jsonc.ps1',
        '.opencode/scripts/qa-gate.mjs',
        '.opencode/scripts/precommit-gate.mjs',
        '.opencode/scripts/verify-mode.mjs',
        '.opencode/ci/qa-gate.yml',
        '.github/workflows/qa-gate.yml',
        '.opencode/scripts/check-template.ps1'
      )
      foreach ($f in $expect) {
        $p = Join-Path $tmpProj ($f -replace '/','\')
        if (Test-Path -LiteralPath $p -PathType Leaf) { Ok "copied $f" } else { Bad "copy missing $f" }
      }
      $globalAgents = Join-Path $tmpHome '.config\opencode\AGENTS.md'
      if (Test-Path -LiteralPath $globalAgents -PathType Leaf) { Ok 'copy writes global AGENTS.md only under the test home' }
      else { Bad 'copy did not use the test home for global AGENTS.md' }

      $stackRecord = Join-Path $tmpProj '.opencode\STACK.md'
      if (Test-Path -LiteralPath $stackRecord) { Bad 'fresh copy inherited a source STACK.md' }
      else { Ok 'fresh copy has no source STACK.md' }
      Set-Content -LiteralPath $stackRecord -Value '# Project stack record' -Encoding ASCII
      $stackHash = (Get-FileHash -LiteralPath $stackRecord).Hash
      $activeWorkflow = Join-Path $tmpProj '.github\workflows\qa-gate.yml'
      if (Test-Path -LiteralPath $activeWorkflow -PathType Leaf) {
        $ciSource = Join-Path $agentsDir 'ci\qa-gate.yml'
        if ((Get-FileHash -LiteralPath $activeWorkflow).Hash -eq (Get-FileHash -LiteralPath $ciSource).Hash) {
          Ok 'fresh copy installs the CI template as the active workflow'
        } else { Bad 'fresh active workflow differs from the CI template' }

        Add-Content -LiteralPath $activeWorkflow -Value '# Project-specific workflow customization'
        $workflowHash = (Get-FileHash -LiteralPath $activeWorkflow).Hash
        $upgradeOutput = & powershell -NoProfile -ExecutionPolicy Bypass -File $copier -Destination $tmpProj -Force 3>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { Bad "copy-to-project -Force exited $LASTEXITCODE" }
        else {
          if ((Test-Path -LiteralPath $stackRecord -PathType Leaf) -and (Get-FileHash -LiteralPath $stackRecord).Hash -eq $stackHash) {
            Ok 'upgrade preserves the existing stack record'
          } else { Bad 'upgrade changed or removed the existing stack record' }
          if ((Test-Path -LiteralPath $activeWorkflow -PathType Leaf) -and (Get-FileHash -LiteralPath $activeWorkflow).Hash -eq $workflowHash) {
            Ok 'upgrade preserves the customized active workflow'
          } else { Bad 'upgrade changed or removed the customized active workflow' }
          if ($upgradeOutput -match 'Active workflow .* was NOT overwritten') { Ok 'upgrade warns about the active workflow diff' }
          else { Bad 'upgrade did not warn about the active workflow diff' }
        }
      }
      if (Test-Path (Join-Path $tmpProj '.opencode\skills\vibe')) { Bad 'copy contains vibe' } else { Ok 'copy excludes vibe' }
      if (Test-Path (Join-Path $tmpProj '.opencode\reference')) { Bad 'copy contains reference' } else { Ok 'copy excludes reference' }
      if (Test-Path (Join-Path $tmpProj '.opencode\global-skills')) { Bad 'copy contains global-skills' } else { Ok 'copy excludes global-skills' }
    }
  } finally {
    foreach ($name in $savedEnv.Keys) {
      [Environment]::SetEnvironmentVariable($name, $savedEnv[$name], 'Process')
    }
    if (-not $KeepTemp -and (Test-Path -LiteralPath $tmpCopy)) { Remove-Item -LiteralPath $tmpCopy -Recurse -Force }
    elseif ($KeepTemp) { Write-Host "Kept copy test fixtures: $tmpCopy" }
  }
}

Write-Host "`n=== Agents load ===" -ForegroundColor Cyan

if ($SkipAgents) {
  Warn 'skipped (-SkipAgents)'
} elseif (-not (Get-Command opencode -ErrorAction SilentlyContinue)) {
  Warn 'opencode not on PATH; skipped'
} else {
  # opencode 2.x dropped `opencode agent list`; the CLI now exposes the agent
  # registry as JSON under `opencode debug agents`.
  $raw = & opencode debug agents 2>&1 | Out-String
  $ids = @()
  try {
    $parsed = $raw | ConvertFrom-Json
    foreach ($a in $parsed) {
      if ($a.PSObject.Properties.Name -contains 'id') { $ids += [string]$a.id }
      elseif ($a.PSObject.Properties.Name -contains 'name') { $ids += [string]$a.name }
    }
  } catch {
    Warn "could not parse 'opencode debug agents' output: $raw"
  }
  if ($ids.Count -gt 0) {
    foreach ($name in @('develop','ui-designer','reviewer','planner','explore')) {
      if ($ids -contains $name) {
        Ok "agent loaded: $name"
      } else {
        Bad "agent not loaded: $name"
      }
    }
  } else {
    Warn "'opencode debug agents' returned no agent ids; skipped"
  }
}

Write-Host "`n=== SOP consistency (eval) ===" -ForegroundColor Cyan

$evalScript = Join-Path $scriptsDir 'eval-consistency.mjs'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Warn 'node not on PATH; consistency eval skipped'
} elseif (-not (Test-Path $evalScript)) {
  Bad 'eval-consistency.mjs missing'
} else {
  # Windows PowerShell wraps native stderr as non-terminating errors. Let the
  # eval report its findings, then use its exit code to mark the check failed.
  $evalOut = & { $ErrorActionPreference = 'Continue'; & node $evalScript 2>&1 } | Out-String
  if ($LASTEXITCODE -eq 0) {
    Ok ($evalOut.Trim())
  } else {
    Bad "consistency eval failed:`n$($evalOut.Trim())"
  }
}

Write-Host "`n=== Summary ===" -ForegroundColor Cyan
Write-Host "failures: $fail   warnings: $warn"
if ($fail -eq 0) {
  Write-Host 'Template smoke test passed.' -ForegroundColor Green
  exit 0
} else {
  Write-Host 'Fix the [FAIL] items.' -ForegroundColor Red
  exit 1
}
