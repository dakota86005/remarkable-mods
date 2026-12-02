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
    name=$(grep -o '"name"[^,}]*' "$id/pack.json" | head -n 1 | sed 's/^"name"[[:space:]]*:[[:space:]]*"//; s/"[[:space:]]*$//')
    [ -n "$name" ] || name=$id
    name=$(printf '%s' "$name" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\r')
    [ $first -eq 1 ] || printf ',' >> "$out"
    printf '{"id":"%s","name":"%s"}' "$id" "$name" >> "$out"
    first=0
    n=$((n + 1))
done
printf ']}\n' >> "$out"
mv "$out" packs.json
echo "packs.json: $n packs"
