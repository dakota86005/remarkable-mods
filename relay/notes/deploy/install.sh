#!/usr/bin/env bash
# Install Paper Notes on the Paper Inbox server (Ubuntu 24.04). Run as root
# from the repo checkout:   bash relay/notes/deploy/install.sh
# Safe to run again: keeps existing keys. Prints the Claude connector URL and
# the tablet's upload key at the end (also saved in /root/paper-notes.txt).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/.." && pwd)"
say() { printf '\n== %s\n' "$*"; }
ip="$(curl -fsS4 --max-time 10 https://api.ipify.org || hostname -I | awk '{print $1}')"
host="${NOTES_HOST:-$(echo "$ip" | tr . -).sslip.io}"

say "Packages: pdftotext (poppler-utils), python3, Caddy (HTTPS)"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq poppler-utils python3 caddy >/dev/null
pdftotext -v 2>&1 | sed -n 1p

say "rmscene for highlights (shared with the Daybook)"
py=/usr/local/share/daybook/py
if [ ! -f "$py/rmscene-0.8.0-py3-none-any.whl" ]; then
  echo "rmscene not found in $py: run relay/inbox/daybook/deploy/install.sh first (highlights stay off until then)"
fi
rmpath="$py/rmscene-0.8.0-py3-none-any.whl:$py/packaging-23.2-py3-none-any.whl"

say "Node packages"
cd "$app"
# the checkout belongs to root; the service only reads node_modules
npm ci --omit=dev --ignore-scripts --no-audit --no-fund --loglevel=error
cd - >/dev/null

say "Settings: /etc/paper-notes/env"
install -d -m 750 -o root -g paper /etc/paper-notes
env=/etc/paper-notes/env
if [ ! -f "$env" ]; then
  token="$(grep -E '^RM_DEVICE_TOKEN=' /etc/paper-inbox/env | head -1 | cut -d= -f2- || true)"
  [ -n "$token" ] || { echo "no RM_DEVICE_TOKEN in /etc/paper-inbox/env" >&2; exit 2; }
  umask 077
  cat >"$env" <<CONF
# Paper Notes. RM_DEVICE_TOKEN is the same reMarkable app login the inbox relay uses (read-only here).
RM_DEVICE_TOKEN=$token
INGEST_KEY=$(openssl rand -hex 24)
MCP_SECRET=$(openssl rand -hex 24)
RMSCENE_PATH=$rmpath
PORT=8788
CONF
  echo "made $env"
fi
# 8787 belongs to the inbox relay; older installs wrote it here too
if grep -q '^PORT=8787$' "$env"; then sed -i 's/^PORT=8787$/PORT=8788/' "$env"; echo "moved Paper Notes to port 8788"; fi
chown root:paper "$env"; chmod 640 "$env"
# shellcheck disable=SC1090
. "$env"
PORT="${PORT:-8788}"

say "Service"
install -m 644 "$here/paper-notes.service" /etc/systemd/system/paper-notes.service
systemctl daemon-reload
systemctl enable paper-notes >/dev/null 2>&1
systemctl restart paper-notes
sleep 2
systemctl is-active paper-notes
ok=
for i in $(seq 1 10); do curl -fsS "http://127.0.0.1:$PORT/notes/health" && { echo; ok=1; break; }; sleep 1; done
[ -n "$ok" ] || { echo "Paper Notes did not start; last log lines:"; journalctl -u paper-notes -n 15 --no-pager; exit 1; }

say "HTTPS: $host (Caddy; only /notes/ is served)"
if [ -f /etc/caddy/Caddyfile ] && ! grep -q "paper-notes" /etc/caddy/Caddyfile && ! grep -q '^:80' /etc/caddy/Caddyfile; then
  cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.before-paper-notes.$(date +%s)"
fi
cat >/etc/caddy/Caddyfile <<CADDY
# paper-notes (written by relay/notes/deploy/install.sh)
$host {
	handle /notes/* {
		reverse_proxy 127.0.0.1:$PORT
	}
	handle {
		respond 404
	}
	log {
		output discard
	}
}
CADDY
systemctl enable caddy >/dev/null 2>&1
systemctl reload caddy 2>/dev/null || systemctl restart caddy
if command -v ufw >/dev/null && ufw status | grep active >/dev/null; then
  ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
fi
for i in $(seq 1 30); do
  curl -fsS "https://$host/notes/health" >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS "https://$host/notes/health" && echo || echo "HTTPS not answering yet (certificate may still be on its way); try again in a minute"

out=/root/paper-notes.txt
umask 077
cat >"$out" <<TXT
Claude connector URL (claude.ai > Settings > Connectors > Add custom connector):
https://$host/notes/mcp/$MCP_SECRET

Tablet setup (on the Mac, tablet plugged in by USB, after installing paper-notes from the Mods app):
ssh root@10.11.99.1 'd=/home/root/.local/share/paper-notes; mkdir -p \$d && printf "URL=https://$host\nKEY=$INGEST_KEY\n" > \$d/config && chmod 600 \$d/config && sh \$d/upload.sh now'
TXT
if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo "" >>"$out"
  echo "Ask on the tablet is off until you add a Claude API key:  bash $here/set-claude-key.sh" >>"$out"
fi
say "Done"
cat "$out"
echo "RESULT: paper-notes installed"
