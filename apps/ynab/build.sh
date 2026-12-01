#!/bin/bash
# Builds the YNAB AppLoad app into ../../packages/ynab/files/... (and dist/ for hand installs).
# Needs Qt's rcc (PySide6 ships one). No native backend: it is all QML.
set -euo pipefail
cd "$(dirname "$0")"
RCC="${RCC:-$(python3 -c 'import PySide6,os; print(os.path.join(os.path.dirname(PySide6.__file__),"Qt","libexec","rcc"))')}"
node harness/test_logic.js
OUT=dist/ynab
rm -rf dist && mkdir -p "$OUT"
# rcc stores each file's modification time; build from a copy with fixed times so the same
# source always gives the same bytes (and the same apk checksum).
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
cp -r ui "$STAGE/ui"
find "$STAGE/ui" -exec touch -h -d @"${SOURCE_DATE_EPOCH:-0}" {} +
{ echo '<RCC><qresource prefix="/">'; (cd "$STAGE" && find ui -type f | LC_ALL=C sort) | sed 's#.*#<file>&</file>#'; echo '</qresource></RCC>'; } > "$STAGE/application.qrc"
(cd "$STAGE" && LC_ALL=C.UTF-8 "$RCC" --binary --no-compress -o resources.rcc application.qrc)
cp "$STAGE/resources.rcc" "$OUT/resources.rcc"
cp manifest.json icon.png "$OUT/"
PKG=../../packages/ynab/files/home/root/xovi/exthome/appload/ynab
rm -rf "$PKG" && mkdir -p "$(dirname "$PKG")" && cp -r "$OUT" "$PKG"
ls -la "$OUT"
