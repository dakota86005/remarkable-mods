#!/bin/sh
# Start the uploader as a transient systemd unit (lives in RAM; xovi starts it again after each boot).
systemctl is-active --quiet paper-notes-upload 2>/dev/null && exit 0
systemctl reset-failed paper-notes-upload 2>/dev/null
systemd-run --quiet --collect --unit=paper-notes-upload -p Nice=10 -p Restart=always -p RestartSec=60 \
	/bin/sh /home/root/.local/share/paper-notes/upload.sh loop >/dev/null 2>&1
exit 0
