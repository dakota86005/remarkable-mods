#!/bin/sh
# Builds ftsbench for x86-64 (native, for comparison) and aarch64 (static musl, for the Paper Pro).
# Needs: gcc (x86) and `pip install ziglang` (cross compiler; zig cc bundles musl for aarch64).
set -e
cd "$(dirname "$0")"
DEFS="-DSQLITE_ENABLE_FTS5 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION -DSQLITE_DEFAULT_MEMSTATUS=1 -DSQLITE_DQS=0 -DSQLITE_OMIT_DEPRECATED -DSQLITE_DEFAULT_CACHE_SIZE=-4000"
mkdir -p out
gcc -O2 $DEFS -Isqlite ftsbench.c sqlite/sqlite3.c -lm -o out/ftsbench-x86_64
python3 -m ziglang cc -target aarch64-linux-musl -mcpu=cortex_a53 -O2 -static -s $DEFS -Isqlite ftsbench.c sqlite/sqlite3.c -o out/ftsbench-aarch64
ls -la out/
file out/* 2>/dev/null || true
