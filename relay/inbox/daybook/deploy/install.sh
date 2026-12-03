#!/usr/bin/env bash
# Install the Daybook on the Paper Inbox server (Ubuntu 24.04). Run as root
# from the repo checkout:   bash relay/inbox/daybook/deploy/install.sh
# Safe to run again. Then add calendars:   bash relay/inbox/daybook/deploy/add-calendar.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
say() { printf '\n== %s\n' "$*"; }
fetch() { # url sha256 dest
  curl -fsSL --retry 3 -o "$3.part" "$1"
  echo "$2  $3.part" | sha256sum -c --quiet - || { rm -f "$3.part"; echo "checksum mismatch for $1" >&2; exit 1; }
  mv "$3.part" "$3"
}

say "Typst 0.13.1 (typesetter)"
if ! /usr/local/bin/typst --version 2>/dev/null | grep -q '^typst 0.13.1'; then
  case "$(uname -m)" in
    x86_64) arch=x86_64; sum=7d214bfeffc2e585dc422d1a09d2b144969421281e8c7f5d784b65fc69b5673f ;;
    aarch64) arch=aarch64; sum=4f5b7ee6e57fb639019ee0f6bffcf940edad228ede6ff5269a9f05a1544ceed4 ;;
    *) echo "no Typst build for $(uname -m)" >&2; exit 1 ;;
  esac
  tmp="$(mktemp -d)"
  fetch "https://github.com/typst/typst/releases/download/v0.13.1/typst-$arch-unknown-linux-musl.tar.xz" "$sum" "$tmp/typst.tar.xz"
  tar -xJf "$tmp/typst.tar.xz" -C "$tmp" --strip-components=1
  install -m 755 "$tmp/typst" /usr/local/bin/typst
  rm -rf "$tmp"
fi
/usr/local/bin/typst --version

say "EB Garamond (SIL Open Font License)"
f=/usr/local/share/daybook/fonts
mkdir -p "$f"
g=https://fonts.gstatic.com/s/ebgaramond/v33
[ -f "$f/EBGaramond-Regular.ttf" ] || fetch "$g/SlGDmQSNjdsmc35JDF1K5E55YMjF_7DPuGi-6_RUAw.ttf" 934aa932b4bc1a75d883f7c3d4d5bbc8278e5e7fcc96d5440bbffd61050cf958 "$f/EBGaramond-Regular.ttf"
[ -f "$f/EBGaramond-Italic.ttf" ] || fetch "$g/SlGFmQSNjdsmc35JDF1K5GRwUjcdlttVFm-rI7e8QI96.ttf" 9d2ca86044b885d085059c7e3bed21d6e31456a81a47761e7ade8cd390ebe71d "$f/EBGaramond-Italic.ttf"
[ -f "$f/EBGaramond-SemiBold.ttf" ] || fetch "$g/SlGDmQSNjdsmc35JDF1K5E55YMjF_7DPuGi-NfNUAw.ttf" b536adfa0f5746cfbd148d8a1a669540366edef2c85c4b49450798a037bd928c "$f/EBGaramond-SemiBold.ttf"
chmod 644 "$f"/*.ttf
ls "$f"

say "rmscene (reads tablet handwriting for the year archive; MIT licence)"
command -v python3 >/dev/null || apt-get install -y python3
py=/usr/local/share/daybook/py
mkdir -p "$py"
pp=https://files.pythonhosted.org/packages
[ -f "$py/rmscene-0.8.0-py3-none-any.whl" ] || fetch "$pp/1b/bb/c98189fa471986c13acb35dbce444345e05d8b58096b4457c1c4b3494443/rmscene-0.8.0-py3-none-any.whl" 78f2bb8a746ceb6428005aa5fcb576eb7cf10ad537d043c49659c950633b01d1 "$py/rmscene-0.8.0-py3-none-any.whl"
[ -f "$py/packaging-23.2-py3-none-any.whl" ] || fetch "$pp/ec/1a/610693ac4ee14fcdf2d9bf3c493370e4f2ef7ae2e19217d7a237ff42367d/packaging-23.2-py3-none-any.whl" 8c491190033a9af7e1d931d0b5dacc2ef47509b34dd0de67ed209b5203fc88c7 "$py/packaging-23.2-py3-none-any.whl"
chmod 644 "$py"/*.whl
ls "$py"

say "Settings: /etc/paper-inbox/daybook.json"
cfg=/etc/paper-inbox/daybook.json
if [ ! -f "$cfg" ]; then
  cat >"$cfg" <<'JSON'
{
  "timeZone": "America/Phoenix",
  "place": { "name": "Tempe", "lat": 33.4255, "lon": -111.94 },
  "folder": "Daybook",
  "calendars": []
}
JSON
  echo "made $cfg (no calendars yet)"
fi
chown root:paper "$cfg"; chmod 640 "$cfg"

say "Timer"
install -m 644 "$here/daybook.service" /etc/systemd/system/daybook.service
install -m 644 "$here/daybook.timer" /etc/systemd/system/daybook.timer
install -m 644 "$here/daybook-archive@.service" "/etc/systemd/system/daybook-archive@.service"
systemctl daemon-reload
systemctl enable --now daybook.timer
systemctl list-timers daybook.timer --no-pager | head -3
echo
echo "RESULT: Daybook installed. Add calendars with: bash relay/inbox/daybook/deploy/add-calendar.sh"
