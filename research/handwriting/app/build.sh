#!/bin/bash
# Builds the Ink research app into dist/ocotillo-ink (an AppLoad app folder). Nothing is installed.
# Needs: Qt's rcc (PySide6 ships one) and the helper built by ../helper/build.sh (static aarch64).
# To try it on the tablet later (only with Dakota's go-ahead): copy dist/ocotillo-ink to
# /home/root/xovi/exthome/appload/ and reopen AppLoad. Remove the folder to uninstall.
set -euo pipefail
cd "$(dirname "$0")"
RCC="${RCC:-$(python3 -c 'import PySide6,os; print(os.path.join(os.path.dirname(PySide6.__file__),"Qt","libexec","rcc"))')}"
HELPER=../helper/out/ocohelper-aarch64
[ -x "$HELPER" ] || { echo "build the helper first: ../helper/build.sh"; exit 1; }
OUT=dist/ocotillo-ink
rm -rf dist && mkdir -p "$OUT/backend" stage/ui/fonts
cp ui/*.qml ui/*.js stage/ui/
for f in EBGaramond-400-normal EBGaramond-400-italic EBGaramond-600-normal; do cp "../mockups/fonts/$f.ttf" stage/ui/fonts/; done
( cd stage && { echo '<RCC><qresource prefix="/">'; find ui -type f | sort | sed 's#.*#<file>&</file>#'; echo '</qresource></RCC>'; } > application.qrc \
  && "$RCC" --binary --no-compress -o "../$OUT/resources.rcc" application.qrc )
rm -rf stage
cp "$HELPER" "$OUT/backend/entry"; chmod 755 "$OUT/backend/entry"
# the concept lexicon, beside the helper (it also looks in its state directory first, for Dakota's own)
cp ../linking/data/lexicon.txt "$OUT/backend/lexicon.txt"
# everyday English for the Register, if built (../helper/tools/make_common_en.py; CC BY-SA 4.0 data, not committed)
COMMON="${COMMON:-../helper/tools/common-en.txt}"
if [ -f "$COMMON" ]; then cp "$COMMON" "$OUT/backend/common-en.txt"; else echo "note: no $COMMON; the Register will not know everyday English"; fi
cp manifest.json "$OUT/"
cp icon.png "$OUT/"   # Claude's placeholder; the real icon comes from Dakota's art
ls -la "$OUT" "$OUT/backend"
