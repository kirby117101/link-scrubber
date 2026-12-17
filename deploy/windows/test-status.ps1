<#
.SYNOPSIS
  Offline checks for manage.ps1 status's "Running:" line. Run by CI on Windows; safe to run by hand.

.DESCRIPTION
  Loads only the helper functions from manage.ps1 (nothing in its switch runs, no task or bot is
  touched) and feeds them fake service processes, a scratch git repository and a scratch data folder.
  Exits 0 when every case passes.
#>
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'manage.ps1'), [ref]$null, [ref]$null)
foreach ($name in 'Invoke-GitQuiet', 'Get-RunningVersionLine') {
    $fn = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true)
    if (-not $fn) { throw "manage.ps1 has no function $name" }
    . ([scriptblock]::Create($fn.Extent.Text))
}

$root = Join-Path ([IO.Path]::GetTempPath()) ("ls-status-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $root | Out-Null
try {
    $Repo = Join-Path $root 'repo'
    $DataDir = Join-Path $root 'data'
    New-Item -ItemType Directory -Force -Path $Repo, $DataDir | Out-Null
    $RunningFile = Join-Path $DataDir 'running-version'
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & git -C $Repo init -q 2>$null
    & git -C $Repo -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m one 2>$null
    $ErrorActionPreference = $old
    $head = Invoke-GitQuiet @('rev-parse', 'HEAD')
    if ($head -notmatch '^[0-9a-f]{40}$') { throw 'scratch repository has no commit' }
    $committed = [datetime]::Parse((Invoke-GitQuiet @('log', '-1', '--format=%cI', 'HEAD')))
    $other = 'a' * 40

    $failures = 0
    function Check([string]$Case, $Procs, [bool]$WantStale, [string]$WantText) {
        $text, $stale = Get-RunningVersionLine $Procs $head
        $ok = ($stale -eq $WantStale) -and ($text -like "*$WantText*")
        Write-Host ("{0} {1}: {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $Case, $text)
        if (-not $ok) { $script:failures++ }
    }
    function Record([string]$Value, [datetime]$When) {
        Set-Content -Path $RunningFile -Value $Value -Encoding ASCII
        (Get-Item $RunningFile).LastWriteTime = $When
    }
    function Proc([datetime]$Start) { , @([pscustomobject]@{ ProcessId = 1; CreationDate = $Start }) }

    $later = $committed.AddHours(1)
    Check 'nothing running' @() $false 'nothing running'

    Record $head $later.AddSeconds(-1)
    Check 'recorded = checkout' (Proc $later) $false $head.Substring(0, 7)

    Record $other $later.AddSeconds(-1)
    Check 'recorded != checkout' (Proc $later) $true 'NOT the checkout'

    Record 'unknown' $later.AddSeconds(-1)
    Check 'recorded unknown' (Proc $later) $false 'git was not found'

    # A record left by an earlier start is ignored; with the service started after the commit that is "not recorded".
    Record $other $later.AddDays(-2)
    Check 'old record ignored' (Proc $later) $false 'not recorded'

    Remove-Item -Force $RunningFile
    Check 'no record, started after commit' (Proc $later) $false 'not recorded'
    # The 2026-12-08 case: service started before the checkout's commit was made.
    Check 'no record, started before commit' (Proc $committed.AddMinutes(-30)) $true 'older than the checkout'
    # A commit made two days ago that only arrived now (an approved version fast-forwarded today):
    # a service started yesterday predates it on disk, though not the commit.
    # The date applies to the commit only; the fast-forward that brings it in is logged with today's time.
    $env:GIT_COMMITTER_DATE = (Get-Date).AddDays(-2).ToString('o')
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $made = "$(& git -C $Repo -c user.name=t -c user.email=t@example.invalid commit-tree 'HEAD^{tree}' -p HEAD -m two 2>$null)".Trim()
    Remove-Item Env:GIT_COMMITTER_DATE
    & git -C $Repo -c user.name=t -c user.email=t@example.invalid merge -q --ff-only $made 2>$null
    $ErrorActionPreference = $old
    $head = Invoke-GitQuiet @('rev-parse', 'HEAD')
    Check 'no record, started after commit but before it arrived' (Proc ((Get-Date).AddDays(-1))) $true 'older than the checkout'

    if ($failures) { Write-Host "$failures case(s) failed." -ForegroundColor Red; exit 1 }
    Write-Host 'manage.ps1 status: all running-version cases pass.'
    exit 0
} finally {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $root
}
