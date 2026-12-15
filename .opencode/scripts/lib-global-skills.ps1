# The receipt records the last installed tree, not just its name. An edited
# or replaced tree is no longer safe to overwrite, even with a receipt.
function Get-OpenCodeSkillFingerprint([string]$Path) {
  $root = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
  $pending = New-Object 'System.Collections.Generic.Stack[System.IO.FileSystemInfo]'
  $entries = New-Object 'System.Collections.Generic.List[string]'
  $pending.Push($root)
  while ($pending.Count -gt 0) {
    $item = $pending.Pop()
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
      throw "Links are not supported in managed skills: $($item.FullName)"
    }
    $relative = $item.FullName.Substring($root.FullName.Length)
    if ($item -is [IO.DirectoryInfo]) {
      $entries.Add("D:$relative")
      foreach ($child in Get-ChildItem -LiteralPath $item.FullName -Force -ErrorAction Stop) {
        $pending.Push($child)
      }
    } else {
      # Use .NET directly instead of Get-FileHash so the helper also works
      # on older Windows PowerShell versions used by some self-hosted runners.
      $stream = [IO.File]::OpenRead($item.FullName)
      $fileSha = [Security.Cryptography.SHA256]::Create()
      try {
        $hash = [BitConverter]::ToString($fileSha.ComputeHash($stream)).Replace('-', '')
      } finally {
        $fileSha.Dispose()
        $stream.Dispose()
      }
      $entries.Add("F:${hash}:$relative")
    }
  }
  $entries.Sort([StringComparer]::Ordinal)
  $sha = [Security.Cryptography.SHA256]::Create()
  try {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($entries -join "`n"))
    return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '')
  } finally { $sha.Dispose() }
}

function Assert-OpenCodeSkillDirectory([string]$Path) {
  if (Test-Path -LiteralPath $Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($item -isnot [IO.DirectoryInfo] -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
      throw "Expected a regular directory: $Path"
    }
  }
}

function Sync-OpenCodeGlobalSkills {
  param([string]$Source, [string]$ConfigDir, [switch]$DryRun)
  $ErrorActionPreference = 'Stop'
  if (-not (Test-Path -LiteralPath $Source)) { return }
  $skills = Join-Path $ConfigDir 'skills'
  $state = Join-Path $ConfigDir '.sop-global-skill-state'
  foreach ($path in @($Source, $ConfigDir, $skills, $state)) { Assert-OpenCodeSkillDirectory $path }

  foreach ($skill in Get-ChildItem -LiteralPath $Source -Directory -Force -ErrorAction Stop) {
    $dest = Join-Path $skills $skill.Name
    $receipt = Join-Path $state ($skill.Name + '.sha256')
    $current = $null
    $recorded = $null
    $exists = Test-Path -LiteralPath $dest
    if ($exists) {
      try {
        Assert-OpenCodeSkillDirectory $dest
        $current = Get-OpenCodeSkillFingerprint $dest
      } catch {
        Write-Host "       global skill '$($skill.Name)': existing path preserved ($($_.Exception.Message))" -ForegroundColor Yellow
        continue
      }
    }
    if (Test-Path -LiteralPath $receipt) {
      $record = Get-Item -LiteralPath $receipt -Force -ErrorAction Stop
      if ($record -isnot [IO.FileInfo] -or ($record.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Write-Host "       global skill '$($skill.Name)': invalid receipt; preserved" -ForegroundColor Yellow
        continue
      }
      $recorded = [IO.File]::ReadAllText($receipt).Trim()
    }

    $wanted = Get-OpenCodeSkillFingerprint $skill.FullName
    if (-not (Test-Path -LiteralPath (Join-Path $skill.FullName 'SKILL.md') -PathType Leaf)) {
      throw "Bundled global skill '$($skill.Name)' is missing SKILL.md"
    }
    if (-not $exists) { $action = 'install' }
    elseif ($current -ceq $wanted) {
      if ($recorded -ceq $wanted) {
        Write-Host "       managed global skill '$($skill.Name)' is up to date"
        continue
      }
      $action = 'register identical'
    } elseif ($current -ceq $recorded) { $action = 'update' }
    else {
      Write-Host "       global skill '$($skill.Name)': name collision or local changes; preserved" -ForegroundColor Yellow
      continue
    }
    if ($DryRun) {
      Write-Host "       DRY: $action global skill '$($skill.Name)'" -ForegroundColor DarkGray
      continue
    }

    [IO.Directory]::CreateDirectory($state) | Out-Null
    $work = Join-Path $state ([guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($work) | Out-Null
    $stage = Join-Path $work 'new'
    $backup = Join-Path $work 'previous'
    $moved = $false
    $published = $false
    $committed = $false
    try {
      if ($action -ne 'register identical') {
        [IO.Directory]::CreateDirectory($skills) | Out-Null
        Copy-Item -LiteralPath $skill.FullName -Destination $stage -Recurse -Force -ErrorAction Stop
        if ((Get-OpenCodeSkillFingerprint $stage) -cne $wanted) { throw 'Staged copy does not match the template' }
        if ($exists) {
          [IO.Directory]::Move($dest, $backup)
          $moved = $true
          if ((Get-OpenCodeSkillFingerprint $backup) -cne $current) { throw 'The installed skill changed during sync' }
        }
        # Directory.Move fails if the destination appeared in the meantime.
        [IO.Directory]::Move($stage, $dest)
      } elseif ((Get-OpenCodeSkillFingerprint $dest) -cne $wanted) {
        throw 'The installed skill changed before registration'
      }
      $published = $true
      $next = Join-Path $work 'receipt.sha256'
      [IO.File]::WriteAllText($next, $wanted)
      if (Test-Path -LiteralPath $receipt) { [IO.File]::Replace($next, $receipt, (Join-Path $work 'previous.sha256')) }
      else { [IO.File]::Move($next, $receipt) }
      $committed = $true
      Write-Host "[OK]   global skill '$($skill.Name)': $action" -ForegroundColor Green
    } finally {
      if ($moved -and -not $published) {
        try { [IO.Directory]::Move($backup, $dest); $moved = $false }
        catch { Write-Warning "Previous skill preserved at $backup; could not restore it: $($_.Exception.Message)" }
      }
      if (-not $moved -or $committed) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Stop }
      elseif ($published) { Write-Warning "Previous skill preserved at $backup because the receipt could not be saved" }
    }
  }
}
