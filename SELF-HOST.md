# Run your own Link-scrubber

You don't have to trust anyone else's copy of this bot. You can run your own, on your own computer, with
your own bot account. Then only you hold the bot's password (its token), only you decide which servers
it's in, and only you decide when its code changes.

This page has two parts:

- **[The easy way](#the-easy-way-windows-one-click)**: Windows, about 10 minutes, mostly clicking.
- **[The full explanation](#the-full-explanation)**: every step by hand, Linux and macOS, and what each
  piece does, for people who want to check everything.

---

## First, the simple version of how it works

- A **Discord bot** is a special Discord account that a program controls. You make one for free on
  Discord's website.
- The **token** is that bot's password. Whoever has it controls the bot. Keep it secret.
- This project is the **program**. It runs on your computer, logs in with the token, and answers
  `/cleanlink` in your server.
- It only works **while your computer is on**. If your PC sleeps, the bot goes quiet until it wakes up.

## Manual or Automatic? Pick one

| | **Manual** (recommended) | **Automatic** |
|---|---|---|
| How you use it | Type `/cleanlink` and paste a link | Just post a link in one chosen channel |
| What the bot can see | Only links you hand it with `/cleanlink` | Every new message in channels it can see |
| Who stops it reading chat | **Discord does.** The bot never asks for messages, so Discord never sends any | The bot's own code ignores messages it doesn't need, but Discord does send them |
| What it does | Posts the clean link (or shows it only to you) | Reposts your message with clean links and your name, then deletes your post |
| Extra Discord settings | None | "Message Content Intent" switch, and the Manage Messages permission |

If you aren't sure, pick **Manual**. You can switch later.

---

## The easy way (Windows, one click)

1. **Download the project.** On the project's GitHub page, click the green **Code** button, then
   **Download ZIP**. Right-click the ZIP, choose **Extract All**, and open the folder.
2. **Double-click `Setup-Link-scrubber.cmd`.** If Windows says "Windows protected your PC" or asks
   whether to run a downloaded file, that's because it came from the internet. You can open the file in
   Notepad first: it only starts `deploy\windows\setup-wizard.ps1`, which is plain text too. Click
   **More info**, then **Run anyway**.
3. **Answer the questions.** The setup:
   - installs Python 3.14 and Git if they're missing (it asks first);
   - opens Discord's Developer Portal and tells you exactly what to click to make your bot;
   - asks **Manual or Automatic**;
   - opens the invite link so you can add the bot to your server;
   - asks for your server ID and a channel ID (it explains how to copy them);
   - asks whether to turn on **automatic updates** (the default is **no**; see [Updates](#updates));
   - installs everything and checks itself (a few minutes);
   - asks for the bot token at a **hidden** prompt and starts the bot.
4. **Try it.** In the channel you picked, type `/cleanlink` and paste a link with `?utm_source=...`
   on the end.

That's it. The bot starts by itself whenever you sign in to Windows.

**To stop, start or check it later:** open the project folder, then `deploy\windows`, right-click an
empty spot, choose **Open in Terminal**, and type `.\manage.ps1 status` (or `stop`, `start`).

**To remove it:** `.\manage.ps1 uninstall -RemoveData`, then delete the project folder, and delete the
application in the Discord Developer Portal.

---

## The full explanation

### What you need

- A computer that stays on while you want the bot running (Windows 10/11, Linux, or macOS).
- **Python 3.14** ([python.org](https://www.python.org/downloads/)) and **Git**
  ([git-scm.com](https://git-scm.com/downloads)).
- A Discord account with **Manage Server** in the server you want the bot in.

### 1. Make your Discord bot

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) and click
   **New Application**. Give it a name.
2. On **General Information**, copy the **Application ID**. It goes into the invite link.
3. On **Bot**:
   - Turn **Public Bot** off if only you should be able to invite it.
   - For **Automatic only**: turn on **Message Content Intent** and save. Manual needs no intents.
   - Click **Reset Token** and copy the token. You'll paste it in step 4. Never put it in a file you
     share, a screenshot or a chat.
4. Invite the bot. Replace `APP_ID` with your Application ID and open the link:
   - Manual: `https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=3072`
     (View Channel, Send Messages)
   - Automatic: `https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=93184`
     (adds Manage Messages, Embed Links, Read Message History)

   Never give the bot Administrator.
5. In Discord, turn on **User Settings > Advanced > Developer Mode**. Right-click your server icon and
   choose **Copy Server ID**. Right-click a text channel and choose **Copy Channel ID**.

### 2. Get the code

```sh
git clone --branch stable https://github.com/kirby117101/link-scrubber.git
cd link-scrubber
```

`stable` is the branch that has passed the tests and review. Use Git, not a ZIP, for a by-hand
install: the installer's self-check compares the files with a known Git version and refuses to run a
copy it can't match.

### 3. Install

**Windows** (ordinary PowerShell, not "Run as administrator"):

```powershell
cd deploy\windows
.\install.ps1 -Guild SERVER_ID -Channel CHANNEL_ID -SourceUrl https://github.com/kirby117101/link-scrubber -PrivacyUrl https://github.com/kirby117101/link-scrubber/blob/HEAD/PRIVACY.md -NoAutoUpdate
```

Add `-AllowAutomatic` for Automatic. Leave out `-NoAutoUpdate` to get approved updates automatically.
The installer creates a private Python environment, installs the hash-locked packages, runs the full
self-check (`collect_evidence.py`), stores settings in `%LOCALAPPDATA%\LinkScrubber` (readable only by
your Windows account) and adds a Task Scheduler task that starts the bot at sign-in. More in
[deploy/windows/README.md](deploy/windows/README.md).

**Linux** (systemd; also fine on a small cloud server):

```sh
sudo deploy/install.sh --guild SERVER_ID --channel CHANNEL_ID \
  --source-url https://github.com/kirby117101/link-scrubber \
  --privacy-url https://github.com/kirby117101/link-scrubber/blob/HEAD/PRIVACY.md
```

Add `--allow-automatic` for Automatic. The service runs as a throwaway system user with no home folder
and a read-only system. See [deploy/README.md](deploy/README.md) and
[deploy/DIGITALOCEAN.md](deploy/DIGITALOCEAN.md).

**macOS or a quick try anywhere:** follow [START-HERE.md](START-HERE.md). It runs the bot in a terminal
window and asks for the token at a hidden prompt each time.

### 4. Store the token and start

- Windows: `.\set-token.ps1` (hidden prompt), then `.\manage.ps1 start`.
- Linux: `sudo deploy/set-token.sh` (hidden prompt), then `sudo systemctl restart link-scrubber`
  (the installer already set it to start at boot).

Check it: `.\manage.ps1 status` on Windows, or `journalctl -u link-scrubber` on Linux. Then run
`/linkstatus` in Discord.

### 5. Choose how it behaves in your server

The channel you installed with is set to Manual. A member with **Manage Server** can change it:

- `/linkpolicy mode:Manual channel:#links` uses another channel.
- `/linkpolicy mode:Automatic channel:#links` turns on Automatic there (only if you installed with it).
- `/linkpolicy mode:off` stops the bot from acting.
- `private_preview:true` shows every result only to the person who asked.
- `keep_affiliate:true` keeps affiliate tags.

### More than one server

By default your copy only works in the server you installed it for. To add more, give their IDs
(`-EnableGuild ID` on Windows, `--enable-guild ID` on Linux). To let **any** server that invites it use
it, add `-OpenServers` / `--open-servers`. Each new server then starts **Off** until one of its
managers runs `/linkpolicy`. If you run an open bot for other people, you are its **operator**: fill
in the two operator lines at the top of [PRIVACY.md](PRIVACY.md) and publish your copy of it.

Running Automatic for servers you don't control means your computer receives their messages: Discord
grants message access per bot, not per server, so an open bot with Automatic allowed receives new
messages from every channel it can see in every server, and drops those outside Automatic channels.
Say so plainly to the people you host for ([WHAT-THE-BOT-SEES.md](WHAT-THE-BOT-SEES.md) is written for
that). If you want Manual servers to get Discord's own guarantee instead, run two bots (two Discord
applications, two installs with different `-DataDir` and `-TaskName`): an open Manual-only one, and an
Automatic one only where people asked for it.

### Updates

- **Automatic updates on:** every 15 minutes your copy checks the project's `stable` branch. When a new
  approved version appears, it moves to it, reinstalls packages if they changed, runs the whole test
  suite, and restarts only if everything passes. If tests fail, it goes back and stays on the old
  version. Only take this if you trust the project's maintainers to review what reaches `stable`.
- **Automatic updates off** (the setup's default): update when you choose. Read the
  [changelog](CHANGELOG.md) and the changes first, then on Windows run `.\manage.ps1 update`, or by hand:
  `git pull --ff-only origin stable`, then restart.
- **Your own fork:** fork the project on GitHub and clone your fork. Updates then come only from you.
  Set `update_channel` in `config.json` to your own branch name to auto-update from your fork.

### What your copy keeps

Only server settings (mode, channel, two on/off choices) go to disk. Submitted links stay in memory for
at most 15 minutes so the buttons work, and are never logged. The full account is in
[PRIVACY.md](PRIVACY.md), and you can check it yourself: run `python -B collect_evidence.py`. It runs
every test and the privacy fixture pack and writes a report to `evidence/`.

### If something goes wrong

| What you see | What to do |
|---|---|
| `/cleanlink` doesn't appear | Re-invite with the link above. It needs the `applications.commands` scope. Then restart the bot |
| Automatic replies under posts instead of replacing them | The bot lacks Manage Messages in that channel (runner.log says so). Opening the Manual invite again resets its role and removes it: use the Automatic invite, or allow Manage Messages for the bot on that channel |
| "This server is not enabled" | Add the server with `-EnableGuild` / `--enable-guild`, or use `-OpenServers` |
| "Link cleaning is off or this channel is not approved" | A manager runs `/linkpolicy mode:Manual channel:#this-channel` |
| Automatic replies instead of reposting | Check `runner.log` (Windows) or `journalctl`: the "Automatic:" line says why |
| "Discord rejected the bot token" | Reset the token in the Developer Portal and run `set-token` again |

Still stuck? Open an issue on GitHub. Never paste your token, server IDs or real links into it.
