#!/usr/bin/env bash
# Turn on the tablet's Ask page: store a Claude API key (console.anthropic.com > API keys)
# in /etc/paper-notes/env and restart. Run as root:  bash relay/notes/deploy/set-claude-key.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
env=/etc/paper-notes/env
[ -f "$env" ] || { echo "run install.sh first" >&2; exit 1; }
read -rsp "Paste your Claude API key (it won't show): " key; echo
case "$key" in sk-ant-*) ;; *) echo "that doesn't look like a Claude API key (sk-ant-...)" >&2; exit 1 ;; esac
tmp="$(mktemp)"; grep -v '^ANTHROPIC_API_KEY=' "$env" >"$tmp" || true
echo "ANTHROPIC_API_KEY=$key" >>"$tmp"
install -m 640 -o root -g paper "$tmp" "$env"; rm -f "$tmp"
systemctl restart paper-notes
sleep 2; systemctl is-active paper-notes
echo "RESULT: Ask is on"
