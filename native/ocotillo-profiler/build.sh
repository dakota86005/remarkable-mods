#!/bin/sh
# Builds ocotillo-profiler.so for the Paper Pro (aarch64, glibc). Plain C, so
# zig is enough: no SDK container needed. Run from this folder.
#   XOVI_REPO=~/Developer/ocotillo-native/vendor/xovi ./build.sh
set -eu
: "${XOVI_REPO:?set XOVI_REPO to a clone of https://github.com/asivery/xovi}"
ZIG="${ZIG:-zig}"
mkdir -p build
python3 "$XOVI_REPO/util/xovigen.py" -o build/xovi.c -H build/xovi.h ocotillo-profiler.xovi
$ZIG cc -target aarch64-linux-gnu.2.35 -shared -fPIC -O2 -g0 -Wall -Wextra \
    -Wno-deprecated-non-prototype -Wno-dollar-in-identifier-extension ${EXTRA_CFLAGS:-} \
    -Ibuild src/main.c build/xovi.c -o build/ocotillo-profiler.so
ls -l build/ocotillo-profiler.so
(md5sum build/ocotillo-profiler.so 2>/dev/null || md5 build/ocotillo-profiler.so)
