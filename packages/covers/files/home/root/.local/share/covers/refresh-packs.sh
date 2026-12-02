#!/bin/sh
# Rebuilds packs/packs.json from the installed cover packs (packs/<id>/pack.json).
# Cover pack packages run this after install and removal. BusyBox-safe.
D=/home/root/.local/share/covers/packs
[ -n "$1" ] && D="$1"
mkdir -p "$D"
cd "$D" || exit 1
out=packs.json.tmp
printf '{"packs":[' > "$out"
first=1
n=0
for d in */; do
    id=${d%/}
    [ -f "$id/pack.json" ] || continue
    # the engine needs a taste or a custom recipe; anything else is not a pack
    grep -qE '"(taste|custom)"[[:space:]]*:' "$id/pack.json" || continue
    # the name is taken as JSON text (escapes and all), so commas and \" in it survive
    name=$(tr -d '\r\n' < "$id/pack.json" | grep -oE '"name"[[:space:]]*:[[:space:]]*"([^"\\]|\\.)*"' | head -n 1 | sed 's/^"name"[[:space:]]*:[[:space:]]*"//; s/"$//')
    [ -n "$name" ] || name=$id
    # folder names go into JSON as they are: skip any that would break it
    case "$id" in *[!A-Za-z0-9._-]*) echo "skipping pack folder '$id' (use a-z, 0-9, . _ -)"; continue ;; esac
    [ $first -eq 1 ] || printf ',' >> "$out"
    printf '{"id":"%s","name":"%s"}' "$id" "$name" >> "$out"
    first=0
    n=$((n + 1))
done
printf ']}\n' >> "$out"
mv "$out" packs.json
echo "packs.json: $n packs"
