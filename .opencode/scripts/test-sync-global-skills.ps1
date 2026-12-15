$ErrorActionPreference = 'Stop'
$root = Join-Path ([IO.Path]::GetTempPath()) ('opencode-skill-test-' + [guid]::NewGuid().ToString('N'))
$src = Join-Path $root 'global-skills'
$cfg = Join-Path $root 'opencode'
$skills = Join-Path $cfg 'skills'

function Put($base, $relative, $value) {
  $path = Join-Path $base $relative
  [IO.Directory]::CreateDirectory((Split-Path -Parent $path)) | Out-Null
  [IO.File]::WriteAllText($path, $value)
}
function Expect($base, $relative, $value) {
  $path = Join-Path $base $relative
  if ([IO.File]::ReadAllText($path) -cne $value) { throw "Unexpected contents: $relative" }
}
function Absent($base, $relative) {
  if (Test-Path -LiteralPath (Join-Path $base $relative)) { throw "Unexpected path: $relative" }
}
function Sync([switch]$DryRun) {
  Sync-OpenCodeGlobalSkills -Source $src -ConfigDir $cfg -DryRun:$DryRun
}

try {
  . (Join-Path $PSScriptRoot 'lib-global-skills.ps1')
  Put $src 'bundle[1]\SKILL.md' 'v1'
  Put $src 'bundle[1]\refs\old.md' 'old'
  Put $src 'collision\SKILL.md' 'bundled'
  Put $src 'legacy\SKILL.md' 'same'
  Put $skills 'collision\SKILL.md' 'external'
  Put $skills 'legacy\SKILL.md' 'same'
  Put $skills 'hallmark\SKILL.md' 'external with a vendored name'
  Put $skills 'my-skill\SKILL.md' 'external'
  Sync -DryRun
  Absent $skills 'bundle[1]'
  Absent $cfg '.sop-global-skill-state'
  Sync
  Expect $skills 'bundle[1]\SKILL.md' 'v1'
  Remove-Item -LiteralPath (Join-Path $src 'bundle[1]\refs\old.md')
  Put $src 'bundle[1]\SKILL.md' 'v2'
  Put $src 'legacy\SKILL.md' 'new version'
  Sync -DryRun
  Expect $skills 'bundle[1]\SKILL.md' 'v1'
  Expect $skills 'legacy\SKILL.md' 'same'
  Sync
  Expect $skills 'bundle[1]\SKILL.md' 'v2'
  Absent $skills 'bundle[1]\refs\old.md'
  Expect $skills 'legacy\SKILL.md' 'new version'
  Put $skills 'bundle[1]\private.md' 'manual addition'
  $private = Get-Item -LiteralPath (Join-Path $skills 'bundle[1]\private.md')
  $private.Attributes = $private.Attributes -bor [IO.FileAttributes]::Hidden
  Put $src 'bundle[1]\SKILL.md' 'v3'
  Sync
  Expect $skills 'bundle[1]\SKILL.md' 'v2'
  Expect $skills 'bundle[1]\private.md' 'manual addition'
  Expect $skills 'collision\SKILL.md' 'external'
  Expect $skills 'hallmark\SKILL.md' 'external with a vendored name'
  Expect $skills 'my-skill\SKILL.md' 'external'
  Remove-Item -LiteralPath (Join-Path $src 'legacy') -Recurse -Force
  Sync
  Expect $skills 'legacy\SKILL.md' 'new version'
} finally {
  if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}
