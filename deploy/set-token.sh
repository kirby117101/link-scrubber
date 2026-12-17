#!/usr/bin/env bash
# Store the Discord bot token for the systemd service, typed or pasted at a hidden prompt.
# The token is written only to /etc/link-scrubber/discord-token (root-only, mode 0600). It is not
# echoed, not passed as an argument and not kept in shell history.
#   sudo /opt/link-scrubber/deploy/set-token.sh
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }
install -d -m 0700 /etc/link-scrubber
read -r -s -p "Paste the bot token (input is hidden), then press Enter: " token
echo
[[ "$token" =~ ^[!-~]{20,512}$ ]] || { echo "That doesn't look like a bot token; nothing was saved." >&2; exit 1; }
umask 077
printf '%s' "$token" > /etc/link-scrubber/discord-token.new
unset token
mv /etc/link-scrubber/discord-token.new /etc/link-scrubber/discord-token
chmod 0600 /etc/link-scrubber/discord-token
echo "Saved. Start or restart with: sudo systemctl restart link-scrubber"
