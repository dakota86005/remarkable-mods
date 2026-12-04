#!/bin/bash
# Try the research helper and the Ink app on the tablet, from the Mac, over USB (root@10.11.99.1).
# Run ONLY with Dakota's go-ahead. Nothing here restarts xochitl or writes into a notebook.
#
#   ./try-on-tablet.sh dry-run <dist dir>    the helper alone, in /tmp on the tablet: snapshot the live
#                                            index, build Ocotillo's index, print counts and timings,
#                                            then delete everything it copied. Leaves no trace.
#   ./try-on-tablet.sh install <dist dir>    copy Ink into AppLoad's folder. Then open AppLoad, tap Reload, tap Ink.
#   ./try-on-tablet.sh probe                 after opening Ink once: print its probe line from xochitl's log (can an
#                                            AppLoad app reach xochitl's library and a window navigator?) and any
#                                            "Ink open:" lines from a "turn to page N". Read only.
#   ./try-on-tablet.sh uninstall             remove Ink and the helper's state directory.
#
# <dist dir> is dist/ocotillo-ink from ./build.sh (resources.rcc, manifest.json, backend/entry, backend/lexicon.txt,
# and backend/common-en.txt when built).
# Output is counts and timings only: no note text is printed.
set -euo pipefail
TABLET="${TABLET:-root@10.11.99.1}"
X=/home/root/.local/share/remarkable/xochitl
APP=/home/root/xovi/exthome/appload/ocotillo-ink
STATE=/home/root/.local/share/ocotillo/ink   # its own folder: ../ocotillo also holds the ocotillo-screens plates
cmd="${1:-}"; dist="${2:-}"

case "$cmd" in
dry-run)
    [ -x "$dist/backend/entry" ] || { echo "no helper in $dist/backend/entry"; exit 1; }
    ssh "$TABLET" 'mkdir -p /tmp/oco-try'
    scp -q "$dist/backend/entry" "$TABLET:/tmp/oco-try/ocohelper"
    scp -q "$dist/backend/lexicon.txt" "$TABLET:/tmp/oco-try/lexicon.txt"
    [ -f "$dist/backend/common-en.txt" ] && scp -q "$dist/backend/common-en.txt" "$TABLET:/tmp/oco-try/common-en.txt"
    ssh "$TABLET" X="$X" 'sh -s' <<'EOF'
set -e
cd /tmp/oco-try
echo "== snapshot (backup API, read-only on the live index)"
./ocohelper snapshot "$X/rm-search-index.db" copy.db
echo "== build (reads the copy and the .rm files; writes only /tmp/oco-try)"
export OCO_LEXICON=/tmp/oco-try/lexicon.txt OCO_COMMON=/tmp/oco-try/common-en.txt
./ocohelper build copy.db "$X" derived.db
echo "== rebuild with nothing changed"
./ocohelper build copy.db "$X" derived.db
echo "== status"
./ocohelper q derived.db status 2>/dev/null
echo "== counts"
for v in contents loose_ends errata unread; do echo "$v: $(./ocohelper q derived.db $v 2>/dev/null | wc -l)"; done
echo "register: $(./ocohelper q derived.db register 2>/dev/null | sed -n 's/.*"entries":\([0-9]*\).*"kinds":\({[^}]*}\).*/\1 entries \2/p')"
echo "catalog: $(./ocohelper q derived.db catalog 2>/dev/null | wc -l) cards, $(./ocohelper q derived.db catalog 2>/dev/null | grep -c '"subjects":\[{') with subjects, $(./ocohelper q derived.db catalog 2>/dev/null | grep -c '"contents":\[{') with headings, $(./ocohelper q derived.db catalog 2>/dev/null | grep -c '"first":[1-9]') dated"
H=$(./ocohelper q derived.db heads 2>/dev/null | head -1)
echo "heads: $(echo "$H" | sed -n 's/.*"heads":\([0-9]*\).*/\1/p') subjects written on 3+ days ($(./ocohelper q derived.db heads 2 2>/dev/null | head -1 | sed -n 's/.*"heads":\([0-9]*\).*/\1/p') on 2+); dated pages span $(( $(echo "$H" | sed -n 's/.*"to":\([0-9]*\).*/\1/p') - $(echo "$H" | sed -n 's/.*"from":\([0-9]*\).*/\1/p') )) days"
echo "echoes today: $(./ocohelper q derived.db echoes 2>/dev/null | head -1 | sed -n 's/.*"echoes":\([0-9]*\).*/\1/p') (lines from pages written this week in earlier years)"
echo "almanac: $(./ocohelper q derived.db almanac 2>/dev/null | head -1 | sed -n 's/.*"year":\([0-9]*\),"years":\[\([^]]*\)\],"pages":\([0-9]*\).*/\3 dated pages in \1 (years: \2)/p')"
echo "tides: $(./ocohelper q derived.db tides 2>/dev/null | sed -n 's/.*"pages":\([0-9]*\),"marks":\([0-9]*\).*/\1 pages, \2 marks/p') (first look: which strokes exist now, by file time; later looks date new ink)"
echo "== related pages, counts only (each page's best explained link; about 10 ms a page)"
./ocohelper q derived.db links 2>/dev/null
echo "slips if the cut were 0.09: $(OCO_SLIP_MIN=0.09 ./ocohelper q derived.db links 2>/dev/null | sed -n 's/.*"slips":\([0-9]*\).*/\1/p')"
echo "== query timings (ms)"
./ocohelper q derived.db concordance the 2>&1 >/dev/null | tail -1
./ocohelper q derived.db concordance the fuzzy 2>&1 >/dev/null | tail -1
./ocohelper q derived.db contents 2>&1 >/dev/null | tail -1
./ocohelper q derived.db register all 2>&1 >/dev/null | tail -1
./ocohelper q derived.db heads 2>&1 >/dev/null | tail -1
P=$(./ocohelper q derived.db loose_ends 2>/dev/null | head -1 | sed -n 's/.*"page":"\([^"]*\)".*"line":\([0-9]*\).*/\1 \2/p')
[ -n "$P" ] && ./ocohelper q derived.db --rm "$X" strip $P 2>&1 >/dev/null | tail -1 || true
R=$(./ocohelper q derived.db contents 2>/dev/null | head -1 | sed -n 's/.*"page":"\([^"]*\)".*/\1/p')
[ -n "$R" ] && ./ocohelper q derived.db related "$R" 2>&1 >/dev/null | tail -1 || true
echo "== sizes"
du -k copy.db derived.db
cd / && rm -rf /tmp/oco-try
echo "== cleaned up /tmp/oco-try"
EOF
    ;;
install)
    [ -f "$dist/resources.rcc" ] && [ -x "$dist/backend/entry" ] || { echo "build dist first: ./build.sh"; exit 1; }
    ssh "$TABLET" "mkdir -p '$APP'"
    scp -qr "$dist/." "$TABLET:$APP/"
    ssh "$TABLET" "chmod 755 '$APP/backend/entry'; ls -la '$APP' '$APP/backend'"
    echo "Installed. On the tablet: open AppLoad, tap Reload, then Ink. Its index goes to $STATE."
    ;;
probe)
    ssh "$TABLET" 'journalctl -u xochitl --no-pager -n 3000 2>/dev/null | grep -oE "Ink (probe|open): .*" | tail -4 || true'
    ;;
uninstall)
    ssh "$TABLET" "rm -rf '$APP' '$STATE'; echo removed"
    echo "On the tablet: open AppLoad and tap Reload."
    ;;
*)
    sed -n '2,15p' "$0"; exit 2 ;;
esac
