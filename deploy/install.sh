#!/usr/bin/env bash
# Install or update Link-scrubber as a systemd service on a fresh Ubuntu 24.04 server.
#
# Run as root from a checkout of the exact release you intend to serve:
#   sudo deploy/install.sh --guild ID --channel ID --source-url HTTPS_URL --privacy-url HTTPS_URL [--enable-guild ID]...
#        [--open-servers] [--allow-automatic]   (see SELF-HOST.md: open servers = anyone may invite it)
#
# What it does: installs Python 3.14 (via uv) under /opt/link-scrubber, copies this checkout there
# read-only, installs the pinned requirements, runs the offline evidence script, and writes the
# systemd unit with your IDs and URLs. It never asks for, reads or prints the bot token, and it only
# starts the service if the token file already exists (see deploy/set-token.sh).
set -euo pipefail

APP=/opt/link-scrubber
UNIT=/etc/systemd/system/link-scrubber.service
TOKEN=/etc/link-scrubber/discord-token
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

die() { echo "install.sh: $*" >&2; exit 1; }
is_id() { [[ "$1" =~ ^[1-9][0-9]{0,19}$ ]]; }
is_url() { [[ "$1" =~ ^https://[A-Za-z0-9][A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/@%+-]*)?$ ]] && (( ${#1} <= 250 )); }

guild="" channel="" source="" privacy="" extra=()
while (( $# )); do
  case "$1" in
    --guild) guild="${2-}"; shift 2 ;;
    --channel) channel="${2-}"; shift 2 ;;
    --source-url) source="${2-}"; shift 2 ;;
    --privacy-url) privacy="${2-}"; shift 2 ;;
    --enable-guild) is_id "${2-}" || die "--enable-guild needs a Discord server ID"; extra+=("--enable-guild" "$2"); shift 2 ;;
    --open-servers) extra+=("--open-servers"); shift ;;
    --allow-automatic) extra+=("--allow-automatic"); shift ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) die "unknown option $1 (see --help)" ;;
  esac
done

[[ $EUID -eq 0 ]] || die "run with sudo"
is_id "$guild" || die "--guild needs your Discord server ID (Developer Mode > Copy Server ID)"
is_id "$channel" || die "--channel needs the approved text channel's ID"
is_url "$source" || die "--source-url must be a plain HTTPS link to this release's source"
is_url "$privacy" || die "--privacy-url must be a plain HTTPS link to your published privacy notice"
[[ -f "$HERE/run_service.py" && -f "$HERE/requirements.txt" ]] || die "run this from the repository checkout"

echo "==> System packages"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ca-certificates curl rsync >/dev/null

if ! command -v uv >/dev/null 2>&1; then
  echo "==> Installing uv (Python installer) to /usr/local/bin"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

echo "==> Copying this checkout to $APP"
if systemctl is-active --quiet link-scrubber; then
  echo "    Stopping the running service for the update"
  systemctl stop link-scrubber
fi
mkdir -p "$APP"
rsync -a --delete --exclude .git --exclude .venv --exclude python --exclude evidence \
  --exclude '*.sqlite*' --exclude '__pycache__' "$HERE/" "$APP/"

echo "==> Python 3.14 and pinned dependencies"
export UV_PYTHON_INSTALL_DIR="$APP/python"
uv python install 3.14 >/dev/null
uv venv --quiet --seed --allow-existing --python 3.14 "$APP/.venv"
uv pip install --quiet --python "$APP/.venv/bin/python" -r "$APP/requirements.txt"

echo "==> Offline evidence run"
( cd "$APP" && "$APP/.venv/bin/python" -B collect_evidence.py ) || die "evidence checks failed; fix before starting the service (report in $APP/evidence)"

chown -R root:root "$APP"
chmod -R go-w "$APP"

echo "==> Writing $UNIT"
exec_line="ExecStart=$APP/.venv/bin/python -B $APP/run_service.py --guild $guild --channel $channel"
for arg in "${extra[@]}"; do exec_line+=" $arg"; done
exec_line+=" --settings /var/lib/link-scrubber/guild-settings.sqlite3 --source-url $source --privacy-url $privacy"
awk -v line="$exec_line" '/^ExecStart=/ { print line; next } /^# Replace both example/ { next } { print }' \
  "$APP/deploy/link-scrubber.service" > "$UNIT"
chmod 0644 "$UNIT"
install -d -m 0700 /etc/link-scrubber
systemctl daemon-reload
systemctl enable link-scrubber >/dev/null

if [[ -s "$TOKEN" ]]; then
  chmod 0600 "$TOKEN"
  systemctl restart link-scrubber
  sleep 5
  systemctl --no-pager --lines=5 status link-scrubber || true
  echo "Done. Now run /linkstatus in your test channel."
else
  echo "Installed but not started: no token yet."
  echo "Next: sudo $APP/deploy/set-token.sh   then   sudo systemctl start link-scrubber"
fi
