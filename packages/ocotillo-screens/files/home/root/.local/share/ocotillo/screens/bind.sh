#!/bin/sh
# Ocotillo screens: show our power-off, restarting and battery-empty plates.
# The stock PNGs live on the read-only system partition. We never write there:
# each start we copy our plates into RAM (/run) and bind-mount each copy over
# the stock file. A reboot without this script, or `bind.sh off`, is stock.
# Copying to RAM first keeps the mounts independent of /home, so they never
# hold up unmounting the encrypted home partition at shutdown.
SRC=/home/root/.local/share/ocotillo/screens
RUN=/run/ocotillo-screens
STOCK=/usr/share/remarkable
FILES="poweroff.png rebooting.png batteryempty.png"

unbind() {
	for f in $FILES; do
		while grep -q " $STOCK/$f " /proc/mounts; do
			umount "$STOCK/$f" 2>/dev/null || break
		done
	done
}

case "$1" in
off)
	unbind
	rm -rf "$RUN"
	echo "ocotillo-screens: stock screens restored"
	exit 0
	;;
esac

unbind
mkdir -p "$RUN"
for f in $FILES; do
	# Only bind a plate that exists and is a real PNG; otherwise stock stays.
	if [ -s "$SRC/$f" ] && [ -f "$STOCK/$f" ] && head -c 8 "$SRC/$f" | grep -q PNG; then
		cp "$SRC/$f" "$RUN/$f" && mount --bind "$RUN/$f" "$STOCK/$f" \
			&& echo "ocotillo-screens: $f" \
			|| echo "ocotillo-screens: could not bind $f, stock kept"
	fi
done
exit 0
