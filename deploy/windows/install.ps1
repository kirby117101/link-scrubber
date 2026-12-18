<#
.SYNOPSIS
  Set up Link-scrubber to run on this Windows PC, restart itself if it stops, and start when you sign in.

.DESCRIPTION
  Run from the deploy\windows folder of a Link-scrubber checkout, in an ordinary (not elevated) PowerShell:

    .\install.ps1 -Guild <server ID> -Channel <channel ID> -SourceUrl https://... -PrivacyUrl https://...

  It creates .venv in the checkout, installs the pinned packages, runs collect_evidence.py and stops if
  any check fails, stores settings under %LOCALAPPDATA%\LinkScrubber, and registers a Task Scheduler task
  that starts the bot at sign-in. It never asks for, reads or prints the bot token: run set-token.ps1 for that.

  -DryRun checks the inputs and prints what would happen without changing anything.
  -NoAutoUpdate turns off automatic updates. By default the running bot checks GitHub every few minutes,
  moves this checkout to a newly APPROVED version (the `stable` branch, moved only after tests and review), runs the offline tests and restarts on the
  new version (see update.ps1); a version that fails its tests is not used.
  -OpenServers lets any server that invites the bot use it (each starts Off until a manager runs /linkpolicy);
  without it only -Guild and any -EnableGuild servers. -EnableGuild adds more approved servers.
  -AllowAutomatic lets a server manager switch a channel to Automatic (the bot answers links posted in
  the channel) with /linkpolicy. Turn on the Message Content intent in the Developer Portal first.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Guild,
    [Parameter(Mandatory)][string]$Channel,
    [Parameter(Mandatory)][string]$SourceUrl,
    [Parameter(Mandatory)][string]$PrivacyUrl,
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA 'LinkScrubber'),
    [string]$TaskName = 'Link-scrubber',
    [switch]$SkipTask,
    [switch]$AllowAutomatic,
    [switch]$OpenServers,
    [string[]]$EnableGuild = @(),
    [switch]$NoAutoUpdate,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Fail([string]$Message) { Write-Host "Stopped: $Message" -ForegroundColor Red; exit 2 }

function Test-DiscordId([string]$Value) {
    if ($Value -notmatch '^[1-9][0-9]{0,19}$') { return $false }
    return ([decimal]$Value -lt [decimal]::Parse('18446744073709551616'))
}

function Test-PublicUrl([string]$Value) {
    # Same rule as run_service.py: HTTPS, no credentials, query or fragment.
    return ($Value.Length -le 250 -and
            $Value -cmatch '^https://[a-zA-Z0-9][a-zA-Z0-9.-]+(:[0-9]{1,5})?(/[a-zA-Z0-9._~/@%+-]*)?$')
}

if (-not (Test-DiscordId $Guild))   { Fail 'Guild must be a Discord server ID (digits only).' }
if (-not (Test-DiscordId $Channel)) { Fail 'Channel must be a Discord channel ID (digits only).' }
foreach ($g in $EnableGuild) { if (-not (Test-DiscordId $g)) { Fail 'EnableGuild must be Discord server IDs (digits only).' } }
if (-not (Test-PublicUrl $SourceUrl))  { Fail 'SourceUrl must be an https:// link with no ?query or #fragment.' }
if (-not (Test-PublicUrl $PrivacyUrl)) { Fail 'PrivacyUrl must be an https:// link with no ?query or #fragment.' }
if ($TaskName -notmatch '^[A-Za-z0-9 ._-]{1,64}$') { Fail 'TaskName may use letters, digits, spaces, dot, dash and underscore.' }
# The data folder ends up inside the scheduled task's command line, so a quote, a trailing backslash or
# shell punctuation would break or change it. Accept only a plain absolute folder on a drive.
$DataDir = $DataDir.TrimEnd('\')
if ($DataDir.Length -gt 200 -or $DataDir -notmatch '^[A-Za-z]:\\[\p{L}\p{N} ._()\\-]+$' -or $DataDir -match '\.\.') {
    Fail 'DataDir must be a full folder path like C:\Users\you\AppData\Local\LinkScrubber, using only letters, digits, spaces, dot, dash, underscore and brackets.'
}

$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
foreach ($f in 'run_service.py', 'requirements.txt', 'collect_evidence.py') {
    if (-not (Test-Path (Join-Path $Repo $f))) { Fail "This does not look like a Link-scrubber checkout ($f missing)." }
}
$Venv = Join-Path $Repo '.venv'
$Python = Join-Path $Venv 'Scripts\python.exe'
$Runner = Join-Path $PSScriptRoot 'run-bot.ps1'
$ConfigPath = Join-Path $DataDir 'config.json'
$TokenPath = Join-Path $DataDir 'discord-token'

Write-Host "Checkout:  $Repo"
Write-Host "Data:      $DataDir (settings database, token file, runner log)"
Write-Host "Server:    $Guild   Channel: $Channel"
Write-Host "Modes:     $(if ($AllowAutomatic) { 'Manual, and Automatic when a manager picks it (Message Content intent must be on)' } else { 'Manual only (rerun with -AllowAutomatic to allow Automatic)' })"
Write-Host "Servers:   $(if ($OpenServers) { 'any server that invites the bot (each starts Off until a manager runs /linkpolicy)' } else { "this one$(if ($EnableGuild.Count) { " and $($EnableGuild.Count) more" })" })"
Write-Host "Updates:   $(if ($NoAutoUpdate) { 'manual (-NoAutoUpdate)' } else { 'automatic: approved versions only (stable branch), tested, then restarted' })"
Write-Host "Task:      $(if ($SkipTask) { 'not registered (-SkipTask)' } else { "'$TaskName' at sign-in for $env:USERNAME" })"
if ($DryRun) { Write-Host 'Dry run: inputs are valid; nothing was changed.' -ForegroundColor Green; exit 0 }

# 1. Python 3.14 and the pinned packages.
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { Fail 'The Python launcher (py) was not found. Install Python 3.14 from python.org first.' }
$ErrorActionPreference = 'Continue'   # Windows PowerShell treats redirected native stderr as errors
& py -3.14 -c "import sys; assert sys.version_info[:2] == (3, 14)" 2>$null
$pyOk = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = 'Stop'
if (-not $pyOk) { Fail 'Python 3.14 is not installed. Install it from python.org, then rerun.' }
if (-not (Test-Path $Python)) {
    Write-Host 'Creating .venv ...'
    & py -3.14 -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail 'Could not create the virtual environment.' }
}
Write-Host 'Installing pinned packages ...'
& $Python -m pip install --disable-pip-version-check -q -r (Join-Path $Repo 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fail 'Package install failed.' }

# 2. A running copy would fail the evidence check (and must not share the database), so stop it first.
if (-not $SkipTask -and (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
    Write-Host 'Stopping the copy from the earlier install ...'
    & (Join-Path $PSScriptRoot 'manage.ps1') stop -DataDir $DataDir -TaskName $TaskName
}

# 3. Refuse to set up a copy that fails its own checks.
Write-Host 'Running collect_evidence.py (a few minutes) ...'
Push-Location $Repo
try { & $Python -B collect_evidence.py; $evidence = $LASTEXITCODE } finally { Pop-Location }
if ($evidence -ne 0) { Fail 'The evidence check did not pass. Read the newest file in evidence\ and fix that first.' }

# 4. Private data folder: only this Windows account can read it.
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
& icacls $DataDir /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'Could not restrict access to the data folder.' }
$config = [ordered]@{ guild = $Guild; channel = $Channel; source_url = $SourceUrl; privacy_url = $PrivacyUrl
                      allow_automatic = [bool]$AllowAutomatic; open_servers = [bool]$OpenServers; enable_guilds = @($EnableGuild)
                      auto_update = -not $NoAutoUpdate; update_minutes = 15; update_channel = 'stable' }
$config | ConvertTo-Json | Set-Content -Path $ConfigPath -Encoding UTF8

# 5. Start at sign-in, restart if the runner itself ever exits.
if (-not $SkipTask) {
    $arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Runner`" -DataDir `"$DataDir`" -TaskName `"$TaskName`""
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $Repo
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    try {
        Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
            -Principal $principal -Description 'Link-scrubber Discord bot (Manual mode). Manage with deploy\windows\manage.ps1.' -Force | Out-Null
    } catch {
        Fail "Task Scheduler refused the task ($($_.Exception.Message)). Rerun this once from PowerShell opened with 'Run as administrator'."
    }
    Write-Host "Registered task '$TaskName'."
}

if (Test-Path $TokenPath) {
    if (-not $SkipTask) {
        Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $DataDir 'stop')
        Start-ScheduledTask -TaskName $TaskName
        Write-Host 'Started. Check with: .\manage.ps1 status' -ForegroundColor Green
    }
} else {
    Write-Host 'Next: run .\set-token.ps1 to store the bot token, then .\manage.ps1 start' -ForegroundColor Yellow
}
