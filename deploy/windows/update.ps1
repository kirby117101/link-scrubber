<#
.SYNOPSIS
  Move this checkout to the newest APPROVED version, safely. Used by run-bot.ps1 and manage.ps1 update.

.DESCRIPTION
  Only a version that has been marked ready is used: the commit on the `stable` branch on GitHub
  (-Channel), which the maintainer moves only after the tests pass and the review is approved. Work in
  progress on other branches is never pulled. The check itself is one small request (git ls-remote);
  nothing is downloaded unless `stable` points at a commit this PC doesn't have yet.

  It fast-forwards to that commit only when that is safe: nothing tracked was edited locally, and the
  approved commit builds on the current one (no rewrites). After moving, it reinstalls packages if requirements.txt changed and runs
  the offline test suite. If the packages or tests fail, it moves back to the previous commit and
  remembers the rejected commit so it is not tried again until the branch moves on.

  -Running is the commit the service is running now (run-bot.ps1 passes it). When the approved version
  is already on disk but the service still runs something else (an earlier move whose restart never
  happened), it runs the tests on what is on disk and asks for a restart, instead of reporting
  "Up to date" forever.

  Prints one line saying what happened. Exit codes:
    0  nothing new is approved (no `stable` yet, or this PC already has it and runs it), or the
       approved commit was rejected earlier
    10 updated (or the service is behind what is on disk); restart the service to use it
    11 updated, and run-bot.ps1 itself changed; restart the runner too
    20 paused: the line says why (local edits, diverged history, no git, GitHub unreachable, or the
       checkout is stuck on a version that failed its checks)
    21 the new version failed its packages or tests; moved back, nothing changed
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Repo,
    [Parameter(Mandatory)][string]$Python,
    [string]$StateFile = '',
    [ValidatePattern('^[A-Za-z0-9._/-]{1,64}$')][string]$Channel = 'stable',
    [ValidatePattern('^[0-9a-f]{40}$')][string]$Running = ''
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Never wait on a credential prompt or a stalled connection: an unattended runner must not hang.
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'Never'

function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'   # Windows PowerShell turns native stderr into errors otherwise
    try {
        $out = & $Exe @Arguments 2>&1
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $old }
    [pscustomobject]@{ Code = $code; Lines = @($out | ForEach-Object { "$_" }) }
}

function Invoke-Git([string[]]$Arguments) {
    Invoke-Native 'git' (@('-C', $Repo, '-c', 'http.lowSpeedLimit=1000', '-c', 'http.lowSpeedTime=30') + $Arguments)
}

function Done([int]$Code, [string]$Text) { Write-Output $Text; exit $Code }

function Short([string]$Sha) { $Sha.Substring(0, 7) }

# Runs the offline tests (after reinstalling packages if requirements.txt changed). Returns $null when
# they pass, otherwise the reason, naming up to three failing tests (test names only, no output).
function Test-Checkout([string[]]$Changed) {
    if ($Changed -contains 'requirements.txt') {
        $pip = Invoke-Native $Python @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', (Join-Path $Repo 'requirements.txt'))
        if ($pip.Code -ne 0) { return 'its packages did not install (stop the bot and rerun install.ps1 to update packages)' }
    }
    Push-Location $Repo
    try { $tests = Invoke-Native $Python @('-B', '-m', 'unittest', 'discover', '-q') } finally { Pop-Location }
    if ($tests.Code -eq 0) { return $null }
    $names = @($tests.Lines | ForEach-Object { if ($_ -match '^(?:FAIL|ERROR): (test_[A-Za-z0-9_]+)') { $Matches[1] } } | Select-Object -Unique -First 3)
    if ($names.Count) { return "its offline tests failed ($($names -join ', '))" }
    return 'its offline tests failed'
}

function Remember-Rejected([string]$Sha) { if ($StateFile) { Set-Content -Path $StateFile -Value $Sha -Encoding ASCII } }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Done 20 'Auto-update paused: git is not installed or not on PATH.' }
if (-not (Test-Path (Join-Path $Repo '.git'))) { Done 20 'Auto-update paused: this folder is not a git checkout.' }

$branch = (Invoke-Git @('rev-parse', '--abbrev-ref', 'HEAD')).Lines | Select-Object -First 1
if ($branch -eq 'HEAD') { Done 20 'Auto-update paused: the checkout is not on a branch.' }
$head = ((Invoke-Git @('rev-parse', 'HEAD')).Lines | Select-Object -First 1).Trim()
$rejected = ''
if ($StateFile -and (Test-Path $StateFile)) { $rejected = "$(Get-Content -Raw -Path $StateFile)".Trim() }

# Cheap check first: which commit is approved? One request, no download.
$remote = Invoke-Git @('ls-remote', 'origin', "refs/heads/$Channel")
if ($remote.Code -ne 0) { Done 20 'Auto-update paused: could not reach GitHub this time (network or sign-in); will try again.' }
$line = $remote.Lines | Where-Object { $_ -match "^[0-9a-f]{40}\s+refs/heads/$([regex]::Escape($Channel))$" } | Select-Object -First 1
if (-not $line) { Done 0 "No approved version published yet; staying on $($head.Substring(0, 7))." }
$target = ($line -split '\s+')[0]
if ($head -eq $target) {
    if ($rejected -eq $head) {
        Done 20 "Auto-update paused: this checkout is on approved version $(Short $head), which failed its checks here; the service stays on what it runs. Update by hand."
    }
    if (-not $Running -or $Running -eq $head) { Done 0 "Up to date at approved version $(Short $head)." }
    # The approved version is on disk but the service never restarted onto it. Check it, then restart.
    $behind = @()
    if ((Invoke-Git @('cat-file', '-e', "$Running^{commit}")).Code -eq 0) {
        $behind = @((Invoke-Git @('diff', '--name-only', $Running, $head)).Lines | ForEach-Object { $_.Trim() })
    }
    $why = Test-Checkout $behind
    if ($why) {
        Remember-Rejected $head
        Done 20 "Auto-update paused: approved version $(Short $head) is on disk but $why; the service stays on $(Short $Running). Update by hand."
    }
    $msg = "Approved version $(Short $head) is on disk but the service still runs $(Short $Running); tests passed, restarting on it."
    Done ($(if ($behind -contains 'deploy/windows/run-bot.ps1') { 11 } else { 10 })) $msg
}
if ((Invoke-Git @('merge-base', '--is-ancestor', $target, 'HEAD')).Code -eq 0) {
    Done 0 "Already past approved version $($target.Substring(0, 7)); staying on $($head.Substring(0, 7))."
}

if ($rejected -eq $target) { Done 0 "Staying on $($head.Substring(0, 7)); $($target.Substring(0, 7)) failed its checks earlier." }

$fetch = Invoke-Git @('fetch', '--quiet', 'origin', "+refs/heads/$($Channel):refs/remotes/origin/$Channel")
if ($fetch.Code -ne 0) { Done 20 'Auto-update paused: could not reach GitHub this time (network or sign-in); will try again.' }
if ((Invoke-Git @('cat-file', '-e', "$target^{commit}")).Code -ne 0) {
    Done 20 'Auto-update paused: the approved version moved while downloading; will try again.'
}
if ((Invoke-Git @('merge-base', '--is-ancestor', 'HEAD', $target)).Code -ne 0) {
    Done 20 "Auto-update paused: this PC's checkout and the approved version have different histories; update by hand."
}
$dirty = (Invoke-Git @('status', '--porcelain', '--untracked-files=no')).Lines | Where-Object { $_.Trim() }
if ($dirty) { Done 20 'Auto-update paused: files in the checkout were edited on this PC; commit or undo them.' }

$changed = @((Invoke-Git @('diff', '--name-only', $head, $target)).Lines | ForEach-Object { $_.Trim() })
$count = ((Invoke-Git @('rev-list', '--count', "$head..$target")).Lines | Select-Object -First 1).Trim()
if ((Invoke-Git @('merge', '--ff-only', '--quiet', $target)).Code -ne 0) { Done 20 'Auto-update paused: git could not fast-forward; update by hand.' }

function Undo([string]$Why) {
    Remember-Rejected $target
    $back = Invoke-Git @('reset', '--keep', $head)
    $now = ((Invoke-Git @('rev-parse', 'HEAD')).Lines | Select-Object -First 1).Trim()
    if ($back.Code -ne 0 -or $now -ne $head) {
        # Never leave this unsaid: the checkout now holds a version that failed, and the next check
        # would otherwise see it as current.
        Done 20 "Auto-update paused: update to $(Short $target) not used ($Why), and git could not move back to $(Short $head); the service stays on what it runs. Update by hand."
    }
    if ($changed -contains 'requirements.txt') {
        Invoke-Native $Python @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', (Join-Path $Repo 'requirements.txt')) | Out-Null
    }
    Done 21 "Update to $(Short $target) not used: $Why. Staying on $(Short $head)."
}

$why = Test-Checkout $changed
if ($why) { Undo $why }

if ($StateFile -and (Test-Path $StateFile)) { Remove-Item -Force -Path $StateFile }
$runnerChanged = $changed -contains 'deploy/windows/run-bot.ps1'
Done ($(if ($runnerChanged) { 11 } else { 10 })) "Updated $($head.Substring(0, 7)) -> approved version $($target.Substring(0, 7)) ($count new commit(s)); tests passed."
