<#
.SYNOPSIS
  Start, stop, check or remove the Link-scrubber task on this PC.

.EXAMPLE
  .\manage.ps1 status
  .\manage.ps1 stop
  .\manage.ps1 start
  .\manage.ps1 restart
  .\manage.ps1 update             # check GitHub for a newly approved version now (it also checks every 15 minutes)
  .\manage.ps1 uninstall            # removes the task, keeps settings and token
  .\manage.ps1 uninstall -RemoveData # also deletes %LOCALAPPDATA%\LinkScrubber
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet('start', 'stop', 'restart', 'status', 'update', 'uninstall')][string]$Action,
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA 'LinkScrubber'),
    [string]$TaskName = 'Link-scrubber',
    [switch]$RemoveData
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$StopFile = Join-Path $DataDir 'stop'
$Log = Join-Path $DataDir 'runner.log'
$UpdateNowFile = Join-Path $DataDir 'update-now'
$RunningFile = Join-Path $DataDir 'running-version'   # written by run-bot.ps1 just before each start

function Invoke-GitQuiet([string[]]$Arguments) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $null }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = & git -C $Repo @Arguments 2>$null } finally { $ErrorActionPreference = $old }
    if ($LASTEXITCODE -ne 0) { return $null }
    return "$out".Trim()
}

function Get-RunningVersionLine($Procs, [string]$DiskSha) {
    # Python loads the code once at start, so a checkout that moved later (a hand pull or checkout) is
    # not what runs. Compare the commit the runner recorded at start with the checkout.
    if (-not $Procs.Count) { return @('nothing running', $false) }
    $start = ($Procs | Measure-Object -Property CreationDate -Minimum).Minimum
    $since = 'started {0:yyyy-MM-dd HH:mm}' -f $start
    $recorded = $null
    if (Test-Path $RunningFile) {
        $file = Get-Item $RunningFile
        # Only trust a record written by the runner that started these processes.
        if ($file.LastWriteTime -le $start.AddSeconds(30) -and $file.LastWriteTime -ge $start.AddMinutes(-5)) {
            $recorded = "$(Get-Content -Raw $RunningFile)".Trim()
        }
    }
    $restart = 'Restart to use the checkout: .\manage.ps1 restart'
    if ($recorded -match '^[0-9a-f]{40}$') {
        if (-not $DiskSha -or $recorded -eq $DiskSha) { return @("$($recorded.Substring(0, 7)), $since", $false) }
        return @("$($recorded.Substring(0, 7)), $since. NOT the checkout ($($DiskSha.Substring(0, 7))). $restart", $true)
    }
    if ($recorded -eq 'unknown') { return @("unknown (git was not found at start), $since", $false) }
    # No record: a runner from before version tracking. The time the checkout last moved (its reflog
    # entry, never earlier than the commit itself) catches a service that started before the checkout
    # arrived, including an older commit pulled or fast-forwarded later.
    $committed = Invoke-GitQuiet @('log', '-1', '--format=%cI', 'HEAD')
    $arrived = $null
    if ($committed) { $arrived = [datetime]::Parse($committed) }
    $moved = Invoke-GitQuiet @('reflog', '-1', '--format=%gd', '--date=unix')
    if ($moved -match '\{([0-9]+)\}') {
        $movedAt = [DateTimeOffset]::FromUnixTimeSeconds([long]$Matches[1]).LocalDateTime
        if (-not $arrived -or $movedAt -gt $arrived) { $arrived = $movedAt }
    }
    if ($arrived -and $start -lt $arrived) {
        return @("older than the checkout: $since, before $($DiskSha.Substring(0, 7)) arrived. $restart", $true)
    }
    return @("not recorded, $since (runner predates version tracking). If the checkout changed since, restart: .\manage.ps1 restart", $false)
}

function Get-ServiceProcesses {
    # Only python processes running this checkout's run_service.py.
    $service = [regex]::Escape((Join-Path $Repo 'run_service.py'))
    @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match $service })
}

function Stop-Bot {
    New-Item -ItemType File -Force -Path $StopFile | Out-Null
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task) { Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue }
    foreach ($p in Get-ServiceProcesses) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
    if (@(Get-ServiceProcesses).Count -eq 0) { Write-Host 'Stopped. It stays stopped until you run: .\manage.ps1 start' }
    else { Write-Host 'A service process is still running; check Task Manager.' -ForegroundColor Yellow; exit 1 }
}

function Get-UpdateSettings {
    # Same rules as run-bot.ps1: auto_update defaults to on, update_channel to 'stable'.
    $cfgPath = Join-Path $DataDir 'config.json'
    $auto = $true; $channel = 'stable'
    if (Test-Path $cfgPath) { try { $c = Get-Content -Raw $cfgPath | ConvertFrom-Json; if (@($c.PSObject.Properties.Name) -contains 'auto_update' -and $c.auto_update -eq $false) { $auto = $false }; if (@($c.PSObject.Properties.Name) -contains 'update_channel' -and "$($c.update_channel)" -match '^[A-Za-z0-9._/-]{1,64}$') { $channel = "$($c.update_channel)" } } catch { } }
    return $auto, $channel
}

function Start-Bot {
        if (-not (Test-Path (Join-Path $DataDir 'discord-token'))) { Write-Host 'No token stored yet. Run .\set-token.ps1 first.' -ForegroundColor Red; exit 2 }
        if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) { Write-Host 'Task not found. Run .\install.ps1 first.' -ForegroundColor Red; exit 2 }
        Remove-Item -Force -ErrorAction SilentlyContinue $StopFile
        Start-ScheduledTask -TaskName $TaskName
        Write-Host 'Started. In Discord, try /linkstatus. Check here with: .\manage.ps1 status'
}

switch ($Action) {
    'start' { Start-Bot }
    'stop' { Stop-Bot }
    'restart' { Stop-Bot; Start-Bot }
    'update' {
        if (@(Get-ServiceProcesses).Count) {
            New-Item -ItemType File -Force -Path $UpdateNowFile | Out-Null
            Write-Host 'Asked the running bot to check GitHub now. If a new version is approved it runs the tests and'
            Write-Host 'restarts on it (about a minute). Then check: .\manage.ps1 status'
        } else {
            $python = Join-Path $Repo '.venv\Scripts\python.exe'
            $null, $channel = Get-UpdateSettings
            & (Join-Path $PSScriptRoot 'update.ps1') -Repo $Repo -Python $python -StateFile (Join-Path $DataDir 'update-rejected') -Channel $channel
            Write-Host 'The bot is not running, so it was not restarted. Start it with: .\manage.ps1 start'
        }
    }
    'status' {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        $procs = @(Get-ServiceProcesses)
        Write-Host ("Task:     " + $(if ($task) { $task.State } else { 'not installed' }))
        Write-Host ("Service:  " + $(if ($procs.Count) { "running (pid $($procs.ProcessId -join ', '))" } else { 'not running' }))
        Write-Host ("Stopped by you: " + $(if (Test-Path $StopFile) { 'yes' } else { 'no' }))
        $version = Invoke-GitQuiet @('log', '-1', '--format=%h %cd', '--date=format:%Y-%m-%d %H:%M')
        $branch = Invoke-GitQuiet @('rev-parse', '--abbrev-ref', 'HEAD')
        $diskSha = Invoke-GitQuiet @('rev-parse', 'HEAD')
        Write-Host ("Version:  " + $(if ($version) { "$version on $branch (checkout)" } else { 'unknown (git not found)' }))
        $running, $stale = Get-RunningVersionLine $procs $diskSha
        if ($stale) { Write-Host ("Running:  " + $running) -ForegroundColor Yellow } else { Write-Host ("Running:  " + $running) }
        $auto, $channel = Get-UpdateSettings
        Write-Host ("Updates:  " + $(if ($auto) { "automatic: approved versions only ('$channel' on GitHub)" } else { 'off (config.json auto_update is false)' }))
        if (Test-Path $Log) { Write-Host 'Last log lines:'; Get-Content -Path $Log -Tail 8 -Encoding UTF8 | ForEach-Object { "  $_" } }
        Write-Host 'A running process does not prove Discord access; /linkstatus in your server does.'
    }
    'uninstall' {
        Stop-Bot
        if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }
        if ($RemoveData -and -not (Test-Path (Join-Path $DataDir 'config.json'))) {
            Write-Host "Task removed. $DataDir does not look like a Link-scrubber data folder, so nothing was deleted." -ForegroundColor Yellow
        } elseif ($RemoveData) { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $DataDir; Write-Host 'Task, settings and token removed.' }
        else { Write-Host "Task removed. Settings and token kept in $DataDir (use -RemoveData to delete)." }
    }
}
