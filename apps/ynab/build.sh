#!/bin/bash
# Builds the YNAB AppLoad app into ../../packages/ynab/files/... (and dist/ for hand installs).
# Needs Qt's rcc (PySide6 ships one). No native backend: 1.0 is all QML.
set -euo pipefail
cd "$(dirname "$0")"
RCC="${RCC:-$(python3 -c 'import PySide6,os; print(os.path.join(os.path.dirname(PySide6.__file__),"Qt","libexec","rcc"))')}"
node harness/test_logic.js
OUT=dist/ynab
rm -rf dist && mkdir -p "$OUT"
{ echo '<RCC><qresource prefix="/">'; find ui -type f | sort | sed 's#.*#<file>&</file>#'; echo '</qresource></RCC>'; } > application.qrc
"$RCC" --binary --no-compress -o "$OUT/resources.rcc" application.qrc
rm application.qrc
cp manifest.json icon.png "$OUT/"
PKG=../../packages/ynab/files/home/root/xovi/exthome/appload/ynab
rm -rf "$PKG" && mkdir -p "$(dirname "$PKG")" && cp -r "$OUT" "$PKG"
ls -la "$OUT"
