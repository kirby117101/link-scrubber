<#
.SYNOPSIS
  Store the Discord bot token for Link-scrubber at a hidden prompt.

.DESCRIPTION
  The token is typed (or pasted) into a masked prompt, checked for the usual Discord shape, and written
  to %LOCALAPPDATA%\LinkScrubber\discord-token, readable only by your Windows account. It is never shown,
  logged, or passed on a command line. If a token was ever exposed, reset it in the Discord Developer
  Portal and run this again.
#>
[CmdletBinding()]
param([string]$DataDir = (Join-Path $env:LOCALAPPDATA 'LinkScrubber'))
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if (-not (Test-Path $DataDir)) { Write-Host 'Run install.ps1 first.' -ForegroundColor Red; exit 2 }
$secure = Read-Host -Prompt 'Paste the bot token (input is hidden)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim()
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}
if ($token -notmatch '^[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{20,}$') {
    $token = $null
    Write-Host 'That does not look like a Discord bot token (three dot-separated parts). Nothing was saved.' -ForegroundColor Red
    exit 2
}
$target = Join-Path $DataDir 'discord-token'
$temp = Join-Path $DataDir ('.token-' + [guid]::NewGuid().ToString('N'))
try {
    [IO.File]::WriteAllText($temp, $token, [Text.UTF8Encoding]::new($false))
    & icacls $temp /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):F" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the token file.' }
    Move-Item -Force -Path $temp -Destination $target
} finally {
    $token = $null
    if (Test-Path $temp) { Remove-Item -Force $temp }
}
Write-Host 'Token saved. Start the bot with: .\manage.ps1 start' -ForegroundColor Green
