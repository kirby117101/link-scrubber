# Host Link-scrubber on a DigitalOcean droplet

About 20 minutes. The owner does the three steps marked **(you)**: paying for the droplet, making
the source public, and entering the bot token. Everything else is copy and paste.

**Cost:** DigitalOcean's smallest Basic droplet (1 GB RAM, listed at $6/month when this was
written). Check the current price on the create page before you confirm.

## Before you start

1. **(you) Publish the source and privacy notice.** A hosted, modified AGPL program must offer its
   exact source to its users (see [NOTICE](../NOTICE.md)). The simplest way: make this GitHub
   repository public, fill in the operator and contact lines in [PRIVACY.md](../PRIVACY.md), and tag
   the release you'll deploy, for example `v0.1.0`. Your two URLs are then:
   - source: `https://github.com/<owner>/link-scrubber/tree/v0.1.0`
   - privacy: `https://github.com/<owner>/link-scrubber/blob/v0.1.0/PRIVACY.md`
2. Have ready: the test server's ID and the approved channel's ID (Discord Developer Mode, then
   right-click > Copy Server ID / Copy Channel ID), and an SSH key on your PC
   (`ssh-keygen -t ed25519` in PowerShell if you don't have one).
3. Stop any copy of the bot running on your PC. One token must have only one running bot, or
   members can get two replies.

## 1. Create the droplet (you)

At https://cloud.digitalocean.com/droplets/new choose:

- **Region:** any; New York or San Francisco are fine.
- **Image:** Ubuntu 24.04 (LTS) x64.
- **Size:** Basic, Regular, the 1 GB / $6 option.
- **Authentication:** SSH key (paste the contents of `~/.ssh/id_ed25519.pub`). Not a password.
- **Hostname:** `link-scrubber`.

Create it and copy its IPv4 address.

## 2. Install

From PowerShell on your PC (replace the address, IDs and URLs):

```powershell
ssh root@203.0.113.10
```

Then on the droplet:

```sh
apt-get update && apt-get install -y git
git clone --branch v0.1.0 --depth 1 https://github.com/<owner>/link-scrubber.git /root/link-scrubber
cd /root/link-scrubber
sudo deploy/install.sh --guild 123456789012345678 --channel 234567890123456789 \
  --source-url https://github.com/<owner>/link-scrubber/tree/v0.1.0 \
  --privacy-url https://github.com/<owner>/link-scrubber/blob/v0.1.0/PRIVACY.md
```

The script installs Python 3.14, the pinned packages and the service, runs the offline evidence
checks (it stops if any fail), and leaves the service installed but not started.

## 3. Enter the token (you)

```sh
sudo /opt/link-scrubber/deploy/set-token.sh
sudo systemctl start link-scrubber
systemctl status link-scrubber --no-pager
```

Paste the token from the Discord Developer Portal at the hidden prompt. Never paste it into chat,
a file you commit, or a command line.

## 4. Check it works

1. In the approved channel run `/linkstatus`, then
   `/cleanlink link:https://example.org/page?utm_source=demo&keep=1`.
2. Expect one bot post reading `Cleaned link from @you: <https://example.org/page>` with **Details** and
   **Delete** buttons, and nothing private left behind.
3. `sudo reboot`, wait a minute, and run `/linkstatus` again. It should answer without you logging in.
4. Copy the evidence record to your PC and keep it with the release:
   `scp root@203.0.113.10:/opt/link-scrubber/evidence/*.md .`

Then work through the Hosting section of [ACCEPTANCE.md](../ACCEPTANCE.md) before inviting
anyone outside your test server.

## Updating to a new release

```sh
cd /root/link-scrubber && git fetch --depth 1 origin tag v0.1.1 && git checkout v0.1.1
sudo deploy/install.sh --guild ... --channel ... --source-url .../tree/v0.1.1 --privacy-url .../blob/v0.1.1/PRIVACY.md
```

The token and server settings are kept. The service restarts on the new code after the checks pass.

## Rollback and shutdown

- Pause: `sudo systemctl stop link-scrubber` (the bot shows Offline; settings are kept).
- Previous release: check out the earlier tag and rerun `install.sh` with its URLs.
- Token exposed: reset it in the Developer Portal, then rerun `set-token.sh` and restart.
- Shut down for good: destroy the droplet in the DigitalOcean dashboard (this stops billing and
  deletes the stored server settings), and remove the bot from your server.
