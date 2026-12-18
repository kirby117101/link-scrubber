# Run Link-scrubber on your Windows PC

This is the proof-of-concept host: the bot runs on your own PC, restarts itself if it stops, and starts
again when you sign in after a reboot. No cloud account or payment is involved. A cloud server
([../DIGITALOCEAN.md](../DIGITALOCEAN.md)) is a later, optional step.

You need Windows 10 or 11, [Python 3.14](https://www.python.org/downloads/windows/) (with the `py`
launcher, which the installer includes) and a checkout of this repository.

## 1. Create the bot in Discord (once)

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an application and
   add a bot user. Leave **every privileged intent off** (Presence, Server Members, Message Content).
2. Copy the application's **Application ID** from its General Information page.
3. Invite it to your test server with only the access it needs. Replace `APP_ID` and open this in your browser:

   ```
   https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=3072
   ```

   `3072` is View Channel plus Send Messages, nothing else: no Administrator, no Manage Messages, no Read
   Message History. Then, in the server, limit the bot to the one channel you want it in.
4. With Discord's Developer Mode on, right-click your server and the channel and choose **Copy ID**.

## 2. Install

Open PowerShell (not as administrator), go to this folder and run:

```powershell
cd path\to\link-scrubber\deploy\windows
Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1 -Guild SERVER_ID -Channel CHANNEL_ID -SourceUrl https://github.com/OWNER/link-scrubber -PrivacyUrl https://github.com/OWNER/link-scrubber/blob/main/PRIVACY.md
```

It creates `.venv`, installs the pinned packages, runs `collect_evidence.py` and stops if any check fails,
keeps its data in `%LOCALAPPDATA%\LinkScrubber` (readable only by your Windows account), and registers a
Task Scheduler task called **Link-scrubber** that starts at sign-in. Add `-DryRun` to check your inputs
without changing anything. If Task Scheduler refuses, run the same command once from PowerShell opened
with **Run as administrator**.

`/linksource` shows the two links to members. Use the public repository's address once it exists. Until
then, for a test with only your own accounts, any of your HTTPS pages will do; the AGPL source offer
matters once other people use your instance.

**Always-on (optional):** add `-AllowAutomatic` to let server managers switch a channel to Automatic with
`/linkpolicy mode:Automatic channel:#name` (and back with `mode:Manual`). First turn on **Message Content
Intent** for the bot in the Discord Developer Portal (Bot page), or Discord refuses the connection.
Without the switch the bot stays in `/cleanlink`-only mode. To have Automatic replace a post that holds
tracking links (repost the same text with clean links, credited to the poster, then delete the original),
also give the bot **Manage Messages** in that channel: open
`https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=93184`
(View Channel, Send Messages, Manage Messages, Embed Links, Read Message History) and Authorize, or turn on
Manage Messages for the bot's role in Server Settings > Roles. Without it, Automatic replies with the cleaned link
and leaves the post alone. Posts with files always get a reply, so no file is lost.

## 3. Store the token

```powershell
.\set-token.ps1
```

Paste the bot token at the hidden prompt. It is saved to a file only your account can read and is never
shown, logged or put on a command line. Never paste it into a chat or a commit. If it is ever exposed,
click **Reset Token** in the Developer Portal and run `set-token.ps1` again.

## 4. Start, check, stop

```powershell
.\manage.ps1 start      # starts now; also starts at every sign-in
.\manage.ps1 status     # task state, version on disk and running, service process, last log lines
.\manage.ps1 stop       # stops now and stays stopped, even after a reboot, until you start it
.\manage.ps1 restart    # stop, then start
.\manage.ps1 update     # check GitHub for a newly approved version right now
.\manage.ps1 uninstall  # removes the task; add -RemoveData to delete settings and token too
```

In Discord, `/linkstatus` is the real check. Then try
`/cleanlink https://example.org/page?utm_source=demo&id=1` and confirm a second account sees only
`https://example.org/page?id=1`. The full live checklist is in [ACCEPTANCE.md](../../ACCEPTANCE.md).

## What to expect

- **It only runs while the PC is on and you are signed in.** If the PC sleeps, Discord shows the bot
  offline and commands fail until it wakes. To keep it up, set **Settings → System → Power → Sleep** to
  **Never** while plugged in. Locking the screen is fine; signing out stops it.
- **Restarts:** if the service exits, the runner restarts it after 10 seconds, backing off to at most
  5 minutes after repeated quick failures. Network drops are handled inside the Discord library.
- **Logs:** `%LOCALAPPDATA%\LinkScrubber\runner.log` keeps start and exit times, coarse status lines and
  the Discord library's own log lines with every text value and ID replaced by `...` (so a sign-in, a
  gateway connect or a rate-limit wait shows, with its seconds, but no link, message or ID does), trimmed
  to the last 500 lines. It never contains the token or any link members submit.
- **Which version is running:** `.\manage.ps1 status` shows the commit on disk and the one the bot runs
  (from `running-version` in the data folder), and warns when they differ. Auto-update restarts a bot that is behind;
  `.\manage.ps1 restart` does it at once.
- **Restarts stop on a setup mistake:** a broken `config.json`, a missing or empty token, or settings the
  service rejects stop the runner with one line in the log instead of restarting forever. Fix it, then
  `.\manage.ps1 start`.
- **One copy only:** don't run the desktop window (`launch_desktop.py`) or `pilot.py` with the same bot
  while this task is running. The runner's lock covers your own Windows sign-in session only, so it can't
  see a copy started by another Windows account or on another PC; run the bot in one place at a time.
- **Data folder:** if you pass `-DataDir`, use a plain full path such as `D:\LinkScrubber`; the installer
  refuses quotes and other punctuation that would break the scheduled task.
- **Updates are automatic, approved versions only.** Work in progress is never pulled. A version is
  approved when the maintainer moves the `stable` branch on GitHub to it, which happens only after the
  tests pass and the review is approved. Every 15 minutes the running bot asks GitHub which commit
  `stable` points at (one small request, no download). When that is newer than what this PC runs, it
  fast-forwards, reinstalls packages if `requirements.txt` changed, runs the offline tests, and restarts
  on the new version; the log says `Updated abc1234 -> approved version def5678`. A version that fails
  its tests is put back and not tried again. It never moves the PC back to an older approved version, and
  it pauses (one log line, no changes) if files in the checkout were edited on this PC, the histories
  differ, or GitHub can't be reached. `.\manage.ps1 update` checks immediately. To turn it off, rerun
  `install.ps1` with `-NoAutoUpdate` (or set `"auto_update": false` in `config.json`).
- **Message Content intent off:** if the bot was installed with `-AllowAutomatic` but the intent is off
  in the Developer Portal, Discord refuses that connection. The service then logs one line and carries
  on in `/cleanlink`-only mode, so `/linkstatus` keeps working; turn the intent on and restart to allow
  Automatic.
- **Automatic answers nothing, or replies instead of replacing:** it acts on any message with a link it
  can clean. The log says why once per channel (lines starting `Automatic:`): no Manage Messages means it
  replies instead of replacing the post; no Read Message History means a reply becomes a plain message; no
  View Channel or Send Messages means it can't post at all. Fix those in the channel's permissions for the bot. `/linkpolicy mode:Automatic` also warns.
- **Token rejected:** if Discord rejects the token, the log says so and the runner stops instead of
  retrying. Run `set-token.ps1` with the current token, then `.\manage.ps1 start`.
