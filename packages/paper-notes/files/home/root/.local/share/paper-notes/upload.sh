#!/bin/sh
# Paper Notes uploader: sends the tablet's handwriting index (xochitl's own
# rm-search-index.db, text only, ~2 KB a page) to your Paper Notes server when
# it changes. Never writes to the database; works on a copy.
#   sh upload.sh loop    run forever (started by xovi at boot, as a transient unit)
#   sh upload.sh now     send once, even if nothing changed; prints the result
#   sh upload.sh status
D=${PN_DIR:-/home/root/.local/share/paper-notes}
CONF=$D/config
DB=${PN_DB:-/home/root/.local/share/remarkable/xochitl/rm-search-index.db}
SENT=$D/sent
TMP=/tmp/paper-notes.$$

sig() { stat -c '%Y %s' "$1" 2>/dev/null; }

once() {
	force=$1
	[ -f "$CONF" ] || { echo "no $CONF yet"; return 1; }
	URL=$(sed -n 's/^URL=//p' "$CONF" | sed 's#/*$##'); KEY=$(sed -n 's/^KEY=//p' "$CONF")
	[ -n "$URL" ] && [ -n "$KEY" ] || { echo "config needs URL= and KEY="; return 1; }
	[ -f "$DB" ] || { echo "no handwriting index on this tablet yet"; return 1; }
	s=$(sig "$DB")
	[ -z "$force" ] && [ "$s" = "$(cat "$SENT" 2>/dev/null)" ] && return 0
	# xochitl rewrites the file in place: skip while it is mid-write
	[ -e "$DB-journal" ] && return 0
	cp "$DB" "$TMP.db" || return 1
	[ "$s" = "$(sig "$DB")" ] || { rm -f "$TMP.db"; return 0; }
	# BusyBox wget sends --post-file as a C string (stops at the first zero byte),
	# so the gzipped copy travels as base64 text.
	gzip -c "$TMP.db" | openssl base64 -A > "$TMP.gz"; rm -f "$TMP.db"
	if wget -q -T 60 -O "$TMP.out" --header "Authorization: Bearer $KEY" \
		--header "Content-Type: text/plain" --post-file "$TMP.gz" "$URL/notes/ingest"; then
		echo "$s" > "$SENT"
		date -u +%Y-%m-%dT%H:%M:%SZ > "$D/last-ok"
		echo "sent: $(cat "$TMP.out")"
		rc=0
	else
		echo "upload failed (offline, or server refused); will retry"
		rc=1
	fi
	rm -f "$TMP.gz" "$TMP.out"
	return $rc
}

case "$1" in
loop)
	sleep 30
	while :; do
		once >/dev/null 2>&1
		sleep 120
	done
	;;
now) once force ;;
status)
	echo "last sent: $(cat "$D/last-ok" 2>/dev/null || echo never)"
	echo "index: $(sig "$DB")   sent: $(cat "$SENT" 2>/dev/null)"
	systemctl is-active paper-notes-upload 2>/dev/null
	;;
*) echo "usage: $0 loop|now|status"; exit 2 ;;
esac
