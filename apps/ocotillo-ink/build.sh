#!/bin/bash
# Builds Ink into ../../packages/ocotillo-ink/files/... (and dist/ for hand installs).
# Needs Qt's rcc (PySide6 ships one) and what helper/build.sh needs: gcc, zig (`pip install ziglang`) and the
# SQLite amalgamation in helper/sqlite/. The everyday-English list comes from helper/tools/make_common_en.py
# (CC BY-SA 4.0 data); without a fresh one, the copy already in the package is kept.
set -euo pipefail
cd "$(dirname "$0")"
RCC="${RCC:-$(python3 -c 'import PySide6,os; print(os.path.join(os.path.dirname(PySide6.__file__),"Qt","libexec","rcc"))')}"
PKG=../../packages/ocotillo-ink/files/home/root/xovi/exthome/appload/ocotillo-ink
COMMON="${COMMON:-helper/tools/common-en.txt}"
[ -f "$COMMON" ] || COMMON="$PKG/backend/common-en.txt"
[ -f "$COMMON" ] || { echo "no common-en.txt: run helper/tools/make_common_en.py first"; exit 1; }
helper/build.sh >/dev/null
OUT=dist/ocotillo-ink
rm -rf dist && mkdir -p "$OUT/backend"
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
cp helper/out/ocohelper-aarch64 "$OUT/backend/entry" && chmod 755 "$OUT/backend/entry"
cp data/lexicon.txt "$OUT/backend/lexicon.txt"            # the sample concept lexicon (abbreviation search)
cp "$COMMON" "$OUT/backend/common-en.txt.new" && mv "$OUT/backend/common-en.txt.new" "$OUT/backend/common-en.txt"
cp data/common-en.NOTICE.txt "$OUT/backend/common-en.NOTICE.txt"
rm -rf "$PKG" && mkdir -p "$(dirname "$PKG")" && cp -r "$OUT" "$PKG"
ls -la "$OUT" "$OUT/backend"
