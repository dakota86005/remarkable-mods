# Paper Inbox relay, server edition

reMarkable's cloud refuses requests from Google's servers, so the Apps Script
edition can't reach it. This edition runs the same rules (`src/core.js`) as a
small Node service on your own server:

- It reads Gmail over IMAP with a Google **app password**, and stays connected
  (IDLE) so mail is filed within seconds. It also checks every 5 minutes for retries.
- It files PDFs and EPUBs into **Inbox** (or `Folder: title`) with the same
  sender checks, labels (**Paper/Filed**, **Paper/Refused**) and 3-day retries.
- It serves `GET /arrivals` (header `Authorization: Bearer <READ_KEY>`) and
  `GET /health` on 127.0.0.1:8787 for the tablet's tray. Put HTTPS in front
  of it later.

State lives in `/var/lib/paper-inbox/state.json`. If it is ever unreadable the
relay keeps the bad copy beside it (`state.json.corrupt-…`) and starts fresh.
Mail already labelled in Gmail is never filed again either way.

## Install (Ubuntu 24.04)

```sh
apt update && apt -y upgrade && apt -y install git ufw
ufw allow OpenSSH && ufw --force enable
curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt -y install nodejs
useradd --system --home /var/lib/paper-inbox --shell /usr/sbin/nologin paper
git clone https://github.com/dakota86005/remarkable-mods /opt/paper-inbox
cd /opt/paper-inbox/relay/inbox && npm ci --omit=dev
install -d -m 700 /etc/paper-inbox
install -m 600 server/deploy/env.example /etc/paper-inbox/env   # then fill it in
cp server/deploy/paper-inbox.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now paper-inbox
journalctl -u paper-inbox -f
```

Gmail app password: turn on 2-Step Verification, then create one at
<https://myaccount.google.com/apppasswords>. Get `RM_DEVICE_TOKEN` with
`npm run probe -- <code>` (code from my.remarkable.com/device/browser/connect).
Make `READ_KEY` with `openssl rand -hex 16`.

Update:

```sh
cd /opt/paper-inbox && git pull && cd relay/inbox && npm ci --omit=dev
cp server/deploy/paper-inbox.service /etc/systemd/system/ && systemctl daemon-reload
systemctl restart paper-inbox
```

A stop or restart lets an upload in progress finish first (up to 90 seconds).
If a required setting is missing the service exits with status 2 and stays
stopped; `journalctl -u paper-inbox` says which.
