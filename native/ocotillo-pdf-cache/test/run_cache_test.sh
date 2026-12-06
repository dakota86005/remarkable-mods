#!/bin/sh
# Cloud test of the repeat cache. Needs: SYSROOT (firmware /usr/lib tree),
# XOVI_SO (xovi.so for aarch64), ZIG, qemu-aarch64, and build/ocotillo-pdf-cache.so.
set -eu
: "${SYSROOT:?}" "${XOVI_SO:?}"
ZIG="${ZIG:-zig}"
T=$(mktemp -d)
mkdir -p "$T/bin" "$T/root/extensions.d" "$T/root/exthome/ocotillo-pdf-cache"
$ZIG cc -target aarch64-linux-gnu.2.35 -O1 test/cache_test.c -o "$T/bin/xochitl_pdf_renderer" \
    -L"$SYSROOT/usr/lib" -l:libpdfium.so -Wl,-z,relro,-z,now -Wl,--allow-shlib-undefined \
    -Wl,--build-id=0x0a05c8044afba6c6ab76531e2989e1edf566759c
cp build/ocotillo-pdf-cache.so "$T/root/extensions.d/"
run() { # name, then qemu args
    name=$1; shift
    rm -f /tmp/ocotillo-pdf-cache-pdf-*.log
    qemu-aarch64 -L "$SYSROOT" "$@" "$T/bin/xochitl_pdf_renderer" >"$T/$name.txt" 2>"$T/$name.err"
    cat /tmp/ocotillo-pdf-cache-pdf-*.log >"$T/$name.log" 2>/dev/null || true
}
H="$T/root/exthome/ocotillo-pdf-cache"
run base
touch "$H/profile-on" "$H/cache-off"          # compare only, never skip
run shadow -E LD_PRELOAD="$XOVI_SO" -E XOVI_ROOT="$T/root"
rm "$H/cache-off"                              # the shipped default plus logging
run cache -E LD_PRELOAD="$XOVI_SO" -E XOVI_ROOT="$T/root"
rm "$H/profile-on"                             # the shipped default: cache on, no log
run quiet -E LD_PRELOAD="$XOVI_SO" -E XOVI_ROOT="$T/root"
cmp "$T/base.txt" "$T/quiet.txt" && [ ! -s "$T/quiet.log" ] && echo "QUIET RUN: pixels identical, no log written"
grep -h "ocotillo-pdf-cache" "$T/quiet.err" "$T/shadow.err" | sort -u
cmp "$T/base.txt" "$T/shadow.txt" && cmp "$T/base.txt" "$T/cache.txt" && echo "PIXELS IDENTICAL in all three runs"
grep '^#' "$T/cache.log"
grep -o 'mut=[0-9/]* fp=[0-9a-f]* rep=[a-z:]*' "$T/shadow.log" >"$T/s.rep"
grep -o 'rep=[a-z:]*' "$T/cache.log" >"$T/c.rep"
paste "$T/base.txt" "$T/s.rep" "$T/c.rep"
if grep -q 'rep=diff' "$T/shadow.log" "$T/cache.log"; then echo "FAIL: rep=diff present"; exit 1; fi
ls "$T/root/exthome/ocotillo-pdf-cache"
