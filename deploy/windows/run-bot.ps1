<#
.SYNOPSIS
  Keep one Link-scrubber service process running and up to date. Started by Task Scheduler; not usually run by hand.

.DESCRIPTION
  Starts run_service.py with the settings and token file in -DataDir, and restarts it after it exits,
  waiting 10 seconds, then longer after repeated quick failures (up to 5 minutes). It stops for good when
  manage.ps1 stop creates the 'stop' file. Only one runner can hold the lock at a time. The log records
  start and exit times and the service's own coarse status lines; never the token or any link.

  Auto-update (on unless config.json has "auto_update": false): every few minutes (config
  "update_minutes", default 15) it runs update.ps1, which asks GitHub which version is approved (the
  `stable` branch, config "update_channel") and moves to it only when it is new, the move is safe and the
  offline tests pass, then restarts the service on the new version. Work in progress is never pulled. If
  run-bot.ps1 itself changed, the runner hands over to a fresh copy of itself. manage.ps1 update asks for
  a check right away.

  Before each start it writes the commit it is starting to 'running-version' in -DataDir, so
  manage.ps1 status can tell when the checkout moved on (a hand pull or checkout) without a restart.
  Each update check is also told that commit, so a service still running an older commit than the
  approved version on disk is tested and restarted on it.
#>
[CmdletBinding()]
param([Parameter(Mandatory)][string]$DataDir, [string]$TaskName = 'Link-scrubber')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Python = Join-Path $Repo '.venv\Scripts\python.exe'
$Service = Join-Path $Repo 'run_service.py'
$Updater = Join-Path $PSScriptRoot 'update.ps1'
$Config = Join-Path $DataDir 'config.json'
$Token = Join-Path $DataDir 'discord-token'
$Settings = Join-Path $DataDir 'guild-settings.sqlite3'
$StopFile = Join-Path $DataDir 'stop'
$UpdateNowFile = Join-Path $DataDir 'update-now'
$RejectedFile = Join-Path $DataDir 'update-rejected'
$OutFile = Join-Path $DataDir 'service-output.txt'
$ErrFile = Join-Path $DataDir 'service-status.txt'
$Log = Join-Path $DataDir 'runner.log'
$RunningFile = Join-Path $DataDir 'running-version'

function Get-CheckoutCommit {
    # The commit the service is about to load. Python reads the code once at start, so this is what runs
    # until the next start, even if the checkout moves on. Empty when git is missing.
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return '' }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $sha = & git -C $Repo rev-parse HEAD 2>$null } finally { $ErrorActionPreference = $old }
    if ("$sha" -match '^[0-9a-f]{40}$') { return "$sha" } else { return '' }
}

function Write-Log([string]$Text) {
    $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Text
    Add-Content -Path $Log -Value $line -Encoding UTF8
    $all = @(Get-Content -Path $Log -Encoding UTF8)
    if ($all.Count -gt 500) { $all[-400..-1] | Set-Content -Path $Log -Encoding UTF8 }
}

$created = $false
$mutex = [Threading.Mutex]::new($false, 'Local\LinkScrubberRunner', [ref]$created)
# Wait briefly: after an update the previous runner may still be handing over.
try { $owned = $mutex.WaitOne(20000) } catch [Threading.AbandonedMutexException] { $owned = $true }
if (-not $owned) { Write-Log 'Another runner is already active; this one exits.'; exit 0 }
try {
    foreach ($p in $Python, $Service, $Config, $Token) {
        if (-not (Test-Path $p)) { Write-Log "Not started: missing $(Split-Path $p -Leaf). Run install.ps1 / set-token.ps1."; exit 1 }
    }
    # Check the setup once, up front. A wrong setting would fail the same way on every restart, so it
    # stops the runner with one clear log line instead of a restart loop.
    $problem = $null
    try { $cfg = Get-Content -Raw -Path $Config | ConvertFrom-Json } catch { $problem = 'config.json is not valid JSON' }
    $idOk = { param($v) "$v" -match '^[1-9][0-9]{0,19}$' -and [decimal]"$v" -lt [decimal]::Parse('18446744073709551616') }
    $urlOk = { param($v) "$v".Length -le 250 -and "$v" -cmatch '^https://[a-zA-Z0-9][a-zA-Z0-9.-]+(:[0-9]{1,5})?(/[a-zA-Z0-9._~/@%+-]*)?$' }
    if (-not $problem) {
        $names = @($cfg.PSObject.Properties.Name)
        foreach ($k in 'guild', 'channel', 'source_url', 'privacy_url') { if ($names -notcontains $k) { $problem = "config.json has no $k" } }
    }
    if (-not $problem -and -not (& $idOk $cfg.guild)) { $problem = 'config.json guild is not a Discord ID' }
    if (-not $problem -and -not (& $idOk $cfg.channel)) { $problem = 'config.json channel is not a Discord ID' }
    if (-not $problem -and -not (& $urlOk $cfg.source_url)) { $problem = 'config.json source_url is not a plain https link' }
    if (-not $problem -and -not (& $urlOk $cfg.privacy_url)) { $problem = 'config.json privacy_url is not a plain https link' }
    $size = (Get-Item -LiteralPath $Token).Length   # size only; the token itself is never read here
    if (-not $problem -and ($size -lt 50 -or $size -gt 4096)) { $problem = 'the token file is empty or not a bot token; run set-token.ps1' }
    if ($problem) { Write-Log "Not started: $problem. Fix it, then run manage.ps1 start."; exit 1 }
    $arguments = @('-B', '-u', $Service, '--guild', $cfg.guild, '--channel', $cfg.channel, '--settings', $Settings,
                   '--token-file', $Token, '--source-url', $cfg.source_url, '--privacy-url', $cfg.privacy_url)
    if (@($cfg.PSObject.Properties.Name) -contains 'allow_automatic' -and $cfg.allow_automatic -eq $true) {
        $arguments += '--allow-automatic'
    }
    if (@($cfg.PSObject.Properties.Name) -contains 'open_servers' -and $cfg.open_servers -eq $true) {
        $arguments += '--open-servers'
    }
    if (@($cfg.PSObject.Properties.Name) -contains 'enable_guilds') {
        foreach ($g in @($cfg.enable_guilds)) {
            if (-not (& $idOk $g)) { Write-Log "Not started: config.json enable_guilds holds something that is not a Discord ID. Fix it, then run manage.ps1 start."; exit 1 }
            $arguments += @('--enable-guild', "$g")
        }
    }
    $argumentLine = ($arguments | ForEach-Object { if ("$_" -match '\s') { '"' + "$_" + '"' } else { "$_" } }) -join ' '

    $autoUpdate = -not (@($cfg.PSObject.Properties.Name) -contains 'auto_update' -and $cfg.auto_update -eq $false)
    $minutes = 15
    if (@($cfg.PSObject.Properties.Name) -contains 'update_minutes' -and "$($cfg.update_minutes)" -match '^[0-9]{1,4}$') {
        $minutes = [Math]::Min([Math]::Max([int]$cfg.update_minutes, 1), 1440)
    }
    $channel = 'stable'
    if (@($cfg.PSObject.Properties.Name) -contains 'update_channel' -and "$($cfg.update_channel)" -match '^[A-Za-z0-9._/-]{1,64}$') {
        $channel = "$($cfg.update_channel)"
    }
    if ($autoUpdate -and -not (Test-Path $Updater)) { $autoUpdate = $false }
    Write-Log $(if ($autoUpdate) { "Auto-update on: using only approved versions ('$channel' on GitHub), checked every $minutes minute(s)." } else { 'Auto-update off.' })
    $script:nextCheck = Get-Date
    $script:lastNote = ''
    $script:running = ''   # the commit the current service was started on; '' while none runs

    # Returns 'none', 'updated' or 'runner'. Logs only changes, so a paused update doesn't fill the log.
    function Update-Now([switch]$Force) {
        if (-not $autoUpdate -and -not $Force) { return 'none' }
        if (-not $Force -and (Get-Date) -lt $script:nextCheck) { return 'none' }
        $script:nextCheck = (Get-Date).AddMinutes($minutes)
        $old = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $extra = @{}
            if ($script:running) { $extra.Running = $script:running }
            $text = (& $Updater -Repo $Repo -Python $Python -StateFile $RejectedFile -Channel $channel @extra 2>&1 | ForEach-Object { "$_" }) -join ' '
            $code = $LASTEXITCODE
        } catch { $text = 'Auto-update check failed; will try again.'; $code = 20 }
        finally { $ErrorActionPreference = $old }
        if ($code -eq 0 -and $text -like 'Up to date*') { $script:lastNote = ''; return 'none' }
        if ($text -ne $script:lastNote) { Write-Log $text; $script:lastNote = $text }
        if ($code -eq 10) { $script:lastNote = ''; return 'updated' }
        if ($code -eq 11) { $script:lastNote = ''; return 'runner' }
        return 'none'
    }

    function Restart-Runner {
        # Hand over to the updated run-bot.ps1: ask Task Scheduler to start the task again a few seconds
        # after this copy exits, or start a copy directly if it isn't running under the task.
        Write-Log 'run-bot.ps1 changed; handing over to the new runner.'
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        $shell = (Get-Process -Id $PID).Path
        if ($task) {
            $cmd = "Start-Sleep -Seconds 5; Start-ScheduledTask -TaskName '$TaskName'"
            Start-Process -FilePath $shell -WindowStyle Hidden -ArgumentList @('-NoProfile', '-Command', $cmd) | Out-Null
        } else {
            Start-Process -FilePath $shell -WindowStyle Hidden -WorkingDirectory $Repo -ArgumentList @(
                '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-DataDir', "`"$DataDir`"") | Out-Null
        }
    }

    function Stop-ServiceProcess($Process) {
        if ($Process -and -not $Process.HasExited) {
            & taskkill.exe /PID $Process.Id /T /F 2>&1 | Out-Null   # the venv python.exe starts a child
            $null = $Process.WaitForExit(10000)
        }
    }

    $script:readOut = 0; $script:readErr = 0
    function Write-ServiceLines {
        foreach ($pair in @(@($OutFile, 'readOut'), @($ErrFile, 'readErr'))) {
            $path, $mark = $pair
            if (-not (Test-Path $path)) { continue }
            try {
                $all = @(Get-Content -Path $path -Encoding UTF8 -ErrorAction Stop)
            } catch { continue }   # still being written; read next time
            $seen = Get-Variable -Scope Script -Name $mark -ValueOnly
            for ($i = $seen; $i -lt $all.Count; $i++) { if ("$($all[$i])".Trim()) { Write-Log ("service: " + "$($all[$i])".Trim()) } }
            Set-Variable -Scope Script -Name $mark -Value $all.Count
        }
    }

    $env:PYTHONUNBUFFERED = '1'
    $delay = 10
    while (-not (Test-Path $StopFile)) {
        if ((Update-Now) -eq 'runner') { Restart-Runner; exit 0 }
        $commit = Get-CheckoutCommit
        # manage.ps1 status compares this with the checkout, so a checkout that moved without a restart shows.
        # Best effort: a locked or unwritable record must never keep the service from starting; status
        # then falls back to comparing the process start time with the checkout's commit.
        try { Set-Content -Path $RunningFile -Value $(if ($commit) { $commit } else { 'unknown' }) -Encoding ASCII -ErrorAction Stop }
        catch { Remove-Item -Force -ErrorAction SilentlyContinue $RunningFile }
        Write-Log ('Starting service.' + $(if ($commit) { " Version $($commit.Substring(0, 7))." } else { '' }))
        $script:running = $commit
        $started = Get-Date
        Remove-Item -Force -ErrorAction SilentlyContinue $OutFile, $ErrFile
        $script:readOut = 0; $script:readErr = 0
        $proc = Start-Process -FilePath $Python -ArgumentList $argumentLine -WorkingDirectory $Repo -NoNewWindow -PassThru `
            -RedirectStandardOutput $OutFile -RedirectStandardError $ErrFile
        $null = $proc.Handle   # keeps ExitCode readable after exit
        $reason = ''
        while (-not $proc.HasExited) {
            Start-Sleep -Seconds 1
            Write-ServiceLines
            if (Test-Path $StopFile) { $reason = 'stop'; Stop-ServiceProcess $proc; break }
            $force = Test-Path $UpdateNowFile
            if ($force) { Remove-Item -Force -ErrorAction SilentlyContinue $UpdateNowFile }
            $result = Update-Now -Force:$force
            if ($force -and $result -eq 'none') { Write-Log 'Update check: nothing new to use.' }
            if ($result -ne 'none') { $reason = $result; Write-Log 'Restarting the service on the new version.'; Stop-ServiceProcess $proc; break }
        }
        $null = $proc.WaitForExit(10000)
        Write-ServiceLines
        $script:running = ''
        $code = $proc.ExitCode
        if ($reason -eq 'stop' -or (Test-Path $StopFile)) { break }
        if ($reason -eq 'runner') { Restart-Runner; exit 0 }
        if ($reason -eq 'updated') { $delay = 10; continue }
        Write-Log "Service exited with code $code."
        if ($code -eq 2) { Write-Log 'The service rejected its settings; not restarting. Rerun install.ps1.'; exit 1 }
        if ($code -eq 3) { Write-Log 'Discord rejected the bot token; not restarting. Run set-token.ps1, then manage.ps1 start.'; exit 1 }
        if (((Get-Date) - $started).TotalMinutes -ge 10) { $delay = 10 } else { $delay = [Math]::Min($delay * 2, 300) }
        Write-Log "Restarting in $delay seconds."
        for ($i = 0; $i -lt $delay -and -not (Test-Path $StopFile); $i++) {
            Start-Sleep -Seconds 1
            # A crash may already be fixed on GitHub, so keep checking while waiting.
            $force = Test-Path $UpdateNowFile
            if ($force) { Remove-Item -Force -ErrorAction SilentlyContinue $UpdateNowFile }
            $result = Update-Now -Force:$force
            if ($result -eq 'runner') { Restart-Runner; exit 0 }
            if ($result -eq 'updated') { $delay = 10; break }
        }
    }
    Write-Log 'Stop requested; runner exits.'
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
