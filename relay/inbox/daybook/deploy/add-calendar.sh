#!/usr/bin/env bash
# Add (or replace) a calendar in the Daybook. Run as root on the server:
#   bash relay/inbox/daybook/deploy/add-calendar.sh                 (asks)
#   bash relay/inbox/daybook/deploy/add-calendar.sh Work "<link>"   (personal: add --personal)
# To list or remove:  ... add-calendar.sh --list   |   --remove "Name"
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
cfg=/etc/paper-inbox/daybook.json
[ -f "$cfg" ] || { echo "run install.sh first" >&2; exit 1; }
case "${1:-}" in
  --list)
    node -e 'const c=require(process.argv[1]);const l=c.calendars||[];if(!l.length)console.log("no calendars yet");for(const k of l)console.log(`${k.name}${k.personal?" (personal)":""}  ${k.url.replace(/^(\w+:\/\/[^/]+).*/,"$1/…")}`)' "$cfg"; exit 0 ;;
  --remove)
    name="${2:?name}"
    node -e 'const fs=require("fs");const p=process.argv[1];const c=JSON.parse(fs.readFileSync(p));c.calendars=c.calendars||[];const n=c.calendars.length;c.calendars=c.calendars.filter(k=>k.name!==process.argv[2]);fs.writeFileSync(p,JSON.stringify(c,null,2)+"\n");console.log(n===c.calendars.length?"no calendar by that name":"removed")' "$cfg" "$name"
    exit 0 ;;
esac
name="${1:-}"; url="${2:-}"; personal="${3:-}"
[ "$personal" = --personal ] && personal=y
[ -n "$name" ] || read -r -p "Calendar name (e.g. Work): " name
[ -n "$url" ] || read -r -p "Paste its .ics link: " url
[ $# -ge 2 ] || read -r -p "Personal calendar? Its events get the clay colour. [y/N] " personal
url="$(printf '%s' "$url" | tr -d '[:space:]')"   # pasted links often carry a stray space or newline
[ -n "$name" ] && [ -n "$url" ] || { echo "need a name and a link" >&2; exit 1; }
case "$url" in http://*|https://*|webcal://*) ;; *) echo "that doesn't look like a link" >&2; exit 1 ;; esac
url="${url/#webcal:/https:}"
printf 'Checking the link... '
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
code="$(curl -sSL --max-time 30 -A "Mozilla/5.0 (Daybook)" -o "$tmp" -w '%{http_code}' "$url" || true)"
if grep -q 'BEGIN:VCALENDAR' "$tmp"; then
  echo "ok ($(grep -c 'BEGIN:VEVENT' "$tmp") events)"
else
  echo "it didn't return a calendar" >&2
  echo "  server answered HTTP ${code:-none}; it began with: $(head -c 120 "$tmp" | tr -d '\r' | tr '\n' ' ')" >&2
  exit 1
fi
NAME="$name" URL="$url" PERSONAL="$personal" node -e '
const fs=require("fs");const p=process.argv[1];const c=JSON.parse(fs.readFileSync(p));
const e={name:process.env.NAME,url:process.env.URL};if(/^y/i.test(process.env.PERSONAL||""))e.personal=true;
c.calendars=(c.calendars||[]).filter(k=>k.name!==e.name);c.calendars.push(e);
fs.writeFileSync(p,JSON.stringify(c,null,2)+"\n");console.log(`saved ${e.name}; ${c.calendars.length} calendar(s) in the Daybook`)' "$cfg"
chown root:paper "$cfg"; chmod 640 "$cfg"
echo "Printing now..."
systemctl start daybook.service || true
journalctl -u daybook --since "-5min" --no-pager -o cat | tail -5
