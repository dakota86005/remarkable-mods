#!/bin/sh
# Runs every time xovi starts (boot via xovi-tripletap, or /home/root/xovi/start).
B=/home/root/.local/share/ocotillo/screens/bind.sh
[ -f "$B" ] && sh "$B" >/dev/null 2>&1
exit 0
