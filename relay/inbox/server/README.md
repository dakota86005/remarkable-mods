# Paper Inbox relay, server edition

reMarkable's cloud refuses requests from Google's servers, so the Apps Script
edition can't reach it. This edition runs the same rules (`src/core.js`) as a
small Node service on your own server:

- It reads Gmail over IMAP with a Google **app password**, and stays connected
  (IDLE) so mail is filed within seconds. It also checks every 5 minutes for retries.
- It files PDFs and EPUBs into **Inbox** (or `Folder: title`) with the same
  sender checks, labels (**Paper/Filed**, **Paper/Refused**) and 3-day retries.
- `#study` anywhere in the subject (`Cardiology: Heart failure review #study`)
  rebuilds each PDF as a **Study PDF** before filing it: two-column papers
  become one column with a dotted note margin, sized for the Paper Pro. It's the
  same code as the free web tool in `docs/study/`. A PDF it can't rebuild is
  filed as it came. This needs Node 22.13 or newer (for pdf.js).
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
cd /opt/paper-inbox/relay/inbox && npm ci --omit=dev --ignore-scripts
install -d -m 700 /etc/paper-inbox
install -m 600 server/deploy/env.example /etc/paper-inbox/env   # then fill it in
cp server/deploy/paper-inbox.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now paper-inbox
bash server/deploy/harden.sh
journalctl -u paper-inbox -f
```

`harden.sh` locks the server down and is safe to run again at any time: SSH
by key only (it leaves SSH alone if root has no key yet), firewall closed to
everything but SSH, automatic security updates (with a restart at 3:30 am
Phoenix time when one is needed), fail2ban, code owned by root, and the
sandboxed service unit. If the service doesn't stay up under the new unit it
puts the old one back. Check you can still log in from a second terminal
before closing the first.

Gmail app password: turn on 2-Step Verification, then create one at
<https://myaccount.google.com/apppasswords>. Get `RM_DEVICE_TOKEN` with
`npm run probe -- <code>` (code from my.remarkable.com/device/browser/connect).
Make `READ_KEY` with `openssl rand -hex 16`.

Update:

```sh
cd /opt/paper-inbox && git pull && cd relay/inbox && npm ci --omit=dev --ignore-scripts
bash server/deploy/harden.sh   # installs the current service unit and restarts it
```

(`--ignore-scripts` because this runs as root: none of the packages need an
install step, so none gets to run one.) A stop or restart lets an upload in
progress finish first (up to 90 seconds). If a required setting is missing
the service exits with status 2 and stays stopped; `journalctl -u paper-inbox`
says which.

## Who can put files on the tablet

- The +paper address only accepts mail from you and from `ALLOWED_SENDERS`.
- For anyone but you, Gmail's own verdict on the message (the first
  `Authentication-Results` line, which Gmail writes) must say DMARC, DKIM or
  SPF passed for the sender's domain. Copies of that line further down the
  message came from the sender and are ignored.
- Strangers and messages over 60 MB (`MAX_MESSAGE_BYTES`) are refused from
  the address lines alone; the body is never downloaded.
- Attachments are recognised by their bytes, not their names; each is at most
  25 MB (`MAX_BYTES`), ten per message. Nothing from an email is written to
  the server's disk or used as a path.
