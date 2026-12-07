#!/usr/bin/env bash
# Install Paper Nomad on the Paper Inbox server. Run as root from the checkout:
#   bash /opt/paper-inbox/relay/inbox/nomad/deploy/install.sh
# Asks for your Supernote Cloud email and password (typed here, stored only in
# /etc/paper-nomad/env, readable by root and the service). Safe to run again;
# run it again to change the login.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/../.." && pwd)"
say() { printf '\n== %s\n' "$*"; }

say "Supernote Cloud login"
read -r -p "Supernote email: " account
read -r -s -p "Supernote password: " password; echo
tmp="$(mktemp)"
( cd "$app" && SUPERNOTE_ACCOUNT="$account" SUPERNOTE_PASSWORD="$password" TOKEN_OUT="$tmp" node --no-warnings nomad/setup.mjs ) || { rm -f "$tmp"; exit 1; }

say "Settings: /etc/paper-nomad/env"
q() { local v="${1//\\/\\\\}"; v="${v//\"/\\\"}"; printf '"%s"' "$v"; }
token="$(grep -E '^RM_DEVICE_TOKEN=' /etc/paper-inbox/env | head -1 | cut -d= -f2- || true)"
[ -n "$token" ] || { echo "no RM_DEVICE_TOKEN in /etc/paper-inbox/env" >&2; exit 2; }
install -d -m 750 -o root -g paper /etc/paper-nomad
umask 077
cat >/etc/paper-nomad/env <<CONF
# Paper Nomad. RM_DEVICE_TOKEN is the same reMarkable login the inbox relay uses.
RM_DEVICE_TOKEN=$token
SUPERNOTE_ACCOUNT=$(q "$account")
SUPERNOTE_PASSWORD=$(q "$password")
POLL_MINUTES=5
CONF
chown root:paper /etc/paper-nomad/env; chmod 640 /etc/paper-nomad/env

say "Service"
install -d -m 700 -o paper -g paper /var/lib/paper-nomad
install -m 600 -o paper -g paper "$tmp" /var/lib/paper-nomad/supernote-token; rm -f "$tmp"
install -m 644 "$here/paper-nomad.service" /etc/systemd/system/paper-nomad.service
systemctl daemon-reload
systemctl enable paper-nomad >/dev/null 2>&1
systemctl restart paper-nomad
sleep 20
systemctl is-active paper-nomad
journalctl -u paper-nomad -n 20 --no-pager -o cat
echo "RESULT: paper-nomad installed. Watch it with: journalctl -u paper-nomad -f"
