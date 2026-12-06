#!/bin/sh
# Runs every time xovi starts: keep the Paper Notes uploader running.
S=/home/root/.local/share/paper-notes/start.sh
[ -f "$S" ] && sh "$S" >/dev/null 2>&1
exit 0
