<#
.SYNOPSIS
  One-click setup: walks you through running your own copy of Link-scrubber on this Windows PC.

.DESCRIPTION
  Started by double-clicking Setup-Link-scrubber.cmd in the project folder. It asks plain questions and
  does every step for you, using the same scripts the manual guide uses (install.ps1, set-token.ps1,
  manage.ps1), so nothing here is hidden or different:

    1. checks for Python 3.14 and Git, and offers to install them with winget (asks first)
    2. gets the project code with Git if this folder isn't a Git copy already
    3. helps you make your own Discord bot and invite it to your server
    4. installs the bot, stores its token at a hidden prompt and starts it

  It never sends your token anywhere but into a file only your Windows account can read, and it never
  turns on automatic updates unless you say yes. Run it again any time to change your answers.
  Read SELF-HOST.md for what each step does.
#>
[CmdletBinding()]
param(
    [string]$UpstreamUrl = 'https://github.com/kirby117101/link-scrubber',
    [string]$CloneTo = (Join-Path $env:USERPROFILE 'link-scrubber')
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Say([string]$Text, [string]$Color = 'Gray') { Write-Host $Text -ForegroundColor $Color }
function Step([string]$Text) { Write-Host ''; Write-Host "== $Text ==" -ForegroundColor Cyan }
function Stop-Setup([string]$Text) { Say "Setup stopped: $Text" Red; Say 'Nothing else was changed. Fix that and double-click Setup again.'; exit 2 }
function Ask-YesNo([string]$Question, [bool]$Default) {
    $hint = if ($Default) { '[Y/n]' } else { '[y/N]' }
    while ($true) {
        $a = (Read-Host "$Question $hint").Trim().ToLower()
        if (-not $a) { return $Default }
        if ($a -in 'y', 'yes') { return $true }
        if ($a -in 'n', 'no') { return $false }
    }
}
function Ask-Id([string]$Question) {
    while ($true) {
        $a = (Read-Host $Question).Trim()
        if ($a -match '^[1-9][0-9]{16,19}$') { return $a }
        Say 'That is not a Discord ID. It is a long number (17 to 20 digits). Try again.' Yellow
    }
}
function Update-PathFromRegistry {
    # winget installs change PATH for new windows only; pick the change up here too.
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user"
}
function Test-Python314 {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { return $false }
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & py -3.14 -c "import sys; assert sys.version_info[:2] == (3, 14)" 2>$null | Out-Null; return ($LASTEXITCODE -eq 0) }
    finally { $ErrorActionPreference = $old }
}
function Install-WithWinget([string]$Id, [string]$Name) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Stop-Setup "$Name is missing and winget isn't available to install it. Install $Name yourself (see SELF-HOST.md), then run Setup again."
    }
    if (-not (Ask-YesNo "$Name is needed and isn't installed. Install it now with winget (Microsoft's installer)?" $true)) {
        Stop-Setup "$Name is needed. Install it yourself (see SELF-HOST.md), then run Setup again."
    }
    & winget install --exact --id $Id --scope user --accept-package-agreements --source winget
    if ($LASTEXITCODE -ne 0) {
        # Some packages only install machine-wide; let winget pick.
        & winget install --exact --id $Id --accept-package-agreements --source winget
    }
    Update-PathFromRegistry
}

Clear-Host
Say 'Link-scrubber setup' Cyan
Say 'This puts your own copy of the Link-scrubber Discord bot on this PC. It runs while you are signed in'
Say 'to Windows, and only you control it. It takes about 10 minutes. Press Ctrl+C at any time to stop.'
Say "You'll need: a Discord account that can manage the server you want the bot in."

# 1. Tools ---------------------------------------------------------------------------------------
Step 'Step 1 of 6: tools'
if (-not (Test-Python314)) { Install-WithWinget 'Python.Python.3.14' 'Python 3.14' }
if (-not (Test-Python314)) { Stop-Setup 'Python 3.14 still is not found. Close this window, open a new one and run Setup again.' }
Say 'Python 3.14: found.' Green
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Install-WithWinget 'Git.Git' 'Git' }
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Setup 'Git still is not found. Close this window, open a new one and run Setup again.' }
Say 'Git: found.' Green

# 2. Code ----------------------------------------------------------------------------------------
Step 'Step 2 of 6: the bot''s code'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$inside = (& git -C $Repo rev-parse --is-inside-work-tree 2>$null) -eq 'true'
$ErrorActionPreference = $old
if (-not $inside) {
    # A downloaded ZIP has no Git history, and the installer checks that the files match a known version.
    Say "This folder is a plain download, not a Git copy. Setup will get the code with Git into:`n  $CloneTo"
    if (Test-Path (Join-Path $CloneTo '.git')) {
        Say 'A copy is already there; using it.'
    } else {
        if (Test-Path $CloneTo) { Stop-Setup "$CloneTo already exists and isn't a Git copy. Move or rename it, then run Setup again." }
        & git clone --quiet --branch stable $UpstreamUrl $CloneTo
        if ($LASTEXITCODE -ne 0) { Stop-Setup 'Git could not download the code. Check your internet connection.' }
    }
    $Repo = (Resolve-Path $CloneTo).Path
}
$Windows = Join-Path $Repo 'deploy\windows'
foreach ($f in 'install.ps1', 'set-token.ps1', 'manage.ps1') {
    if (-not (Test-Path (Join-Path $Windows $f))) { Stop-Setup "$f is missing from $Windows. Download the project again." }
}
Say "Using the code in $Repo" Green

# 3. The Discord bot -----------------------------------------------------------------------------
Step 'Step 3 of 6: make your Discord bot'
Say 'Your copy needs its own bot account. Making one is free:'
Say '  a. On the page that opens, click "New Application", name it (for example "My Link-scrubber") and agree.'
Say '  b. On the "General Information" page, copy the APPLICATION ID.'
Say '  c. Open the "Bot" page on the left. Turn OFF "Public Bot" if only you should be able to invite it.'
if (Ask-YesNo 'Open the Discord Developer Portal in your browser now?' $true) { Start-Process 'https://discord.com/developers/applications' }
$AppId = Ask-Id 'Paste the Application ID'

Write-Host ''
Say 'How should your bot work?'
Say '  1  Manual only (recommended). People type /cleanlink and a link. The bot CANNOT read chat messages:'
Say '     Discord never sends it any.'
Say '  2  Manual + Automatic. Also lets a server manager pick one channel where the bot reads new messages and'
Say '     swaps links that have tracking for clean copies. Needs one more switch in the Developer Portal.'
do { $mode = (Read-Host 'Type 1 or 2').Trim() } until ($mode -in '1', '2')
$automatic = $mode -eq '2'
if ($automatic) {
    Say 'On the "Bot" page, turn ON "Message Content Intent" and click "Save Changes".' Yellow
    Read-Host 'Press Enter when that is done' | Out-Null
}

# 4. Invite --------------------------------------------------------------------------------------
Step 'Step 4 of 6: invite the bot to your server'
$permissions = if ($automatic) { 93184 } else { 3072 }
$invite = "https://discord.com/oauth2/authorize?client_id=$AppId&scope=bot+applications.commands&permissions=$permissions"
Say 'Open this link, pick your server and click Authorize:'
Say "  $invite" White
if (Ask-YesNo 'Open it in your browser now?' $true) { Start-Process $invite }
Read-Host 'Press Enter after the bot has joined your server' | Out-Null

Say 'Now Setup needs two IDs. In Discord: User Settings > Advanced > turn on Developer Mode.'
Say 'Then right-click your server icon > Copy Server ID, and right-click a text channel > Copy Channel ID.'
$Guild = Ask-Id 'Paste the Server ID'
$Channel = Ask-Id 'Paste the ID of the channel where /cleanlink should work first'

# 5. Install -------------------------------------------------------------------------------------
Step 'Step 5 of 6: install'
Say 'Updates: your copy can update itself from the official project (only versions that passed review).'
Say 'That is handy, but it means you trust the project to change the code on your PC. If you would rather'
Say 'check every change yourself, say no and update by hand later (SELF-HOST.md shows how).'
$autoUpdate = Ask-YesNo 'Turn on automatic updates?' $false

$old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$origin = "$(& git -C $Repo remote get-url origin 2>$null)".Trim() -replace '\.git$', ''
$ErrorActionPreference = $old
$source = if ($origin -cmatch '^https://[a-zA-Z0-9][a-zA-Z0-9.-]+(/[a-zA-Z0-9._~/@%+-]*)?$') { $origin } else { $UpstreamUrl }
$installArgs = @{ Guild = $Guild; Channel = $Channel; SourceUrl = $source; PrivacyUrl = "$source/blob/HEAD/PRIVACY.md" }
if ($automatic) { $installArgs.AllowAutomatic = $true }
if (-not $autoUpdate) { $installArgs.NoAutoUpdate = $true }
Say 'Installing. The self-check takes a few minutes; let it finish.'
$global:LASTEXITCODE = 0
& (Join-Path $Windows 'install.ps1') @installArgs
if ($LASTEXITCODE -ne 0) { Stop-Setup 'the installer stopped (its message is above).' }

# 6. Token and start -----------------------------------------------------------------------------
Step 'Step 6 of 6: connect your bot'
Say 'In the Developer Portal, on the "Bot" page, click "Reset Token", confirm, and copy the token.'
Say 'The token is a password for your bot: never share it or paste it anywhere else.'
$global:LASTEXITCODE = 0
& (Join-Path $Windows 'set-token.ps1')
if ($LASTEXITCODE -ne 0) { Stop-Setup 'the token was not saved (see above). Run Setup again to retry.' }
& (Join-Path $Windows 'manage.ps1') start
Say 'Waiting for the bot to sign in ...'
Start-Sleep -Seconds 25
& (Join-Path $Windows 'manage.ps1') status

Write-Host ''
Say 'Done! Try it in Discord:' Green
Say '  /cleanlink in the channel you picked, with any link that has ?utm_source=... on the end.'
Say '  /linkpolicy (server managers) moves it to another channel, makes results private, or turns it off.'
if ($automatic) { Say '  /linkpolicy mode:Automatic channel:#your-channel turns on Automatic in one channel.' }
Say "To stop, start or check the bot later, open PowerShell in $Windows and run .\manage.ps1 status (or stop/start)."
Say 'If something looks wrong, read SELF-HOST.md or open an issue on GitHub.'
