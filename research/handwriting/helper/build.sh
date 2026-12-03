#!/bin/sh
# Builds the research helper for x86-64 (testing) and aarch64 (static musl, Paper Pro).
# Needs gcc, `pip install ziglang`, and the SQLite amalgamation (sqlite3.c/.h, 3.45+) in ./sqlite/
# (fetch from https://sqlite.org/download.html; not committed).
set -e
cd "$(dirname "$0")"
DEFS="-DSQLITE_ENABLE_FTS5 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION -DSQLITE_DQS=0 -DSQLITE_OMIT_DEPRECATED"
mkdir -p out
gcc -O2 -Wall -Wno-misleading-indentation $DEFS -Isqlite ocohelper.c pagegeom.c rmlines.c links.c register.c sqlite/sqlite3.c -lm -o out/ocohelper-x86_64
python3 -m ziglang cc -target aarch64-linux-musl -mcpu=cortex_a53 -O2 -static -s $DEFS -Isqlite ocohelper.c pagegeom.c rmlines.c links.c register.c sqlite/sqlite3.c -o out/ocohelper-aarch64
ls -la out/
