#!/usr/bin/env bash
# Hardening for the server the Paper Inbox relay runs on (Ubuntu 24.04).
# Run as root from the repo checkout:  bash relay/inbox/server/deploy/harden.sh
#
# Safe to run again. It never closes the SSH session you are in, and it will
# not turn off password logins unless root already has an SSH key installed.
# After it finishes, open a SECOND terminal and check you can still log in
# before you close the first one.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
say() { printf '\n== %s\n' "$*"; }

say "SSH: keys only"
if [ -s /root/.ssh/authorized_keys ] && ssh-keygen -lf /root/.ssh/authorized_keys >/dev/null 2>&1; then
  conf=/etc/ssh/sshd_config.d/00-paper-hardening.conf   # 00-: sshd keeps the first value it reads
  cat >"$conf.new" <<'SSH'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin prohibit-password
X11Forwarding no
MaxAuthTries 3
LoginGraceTime 30
SSH
  chmod 644 "$conf.new"
  old=""; [ -f "$conf" ] && old="$(cat "$conf")"
  mv "$conf.new" "$conf"
  if sshd -t; then
    systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
    sshd -T | grep -Ei '^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin) '
  else
    echo "sshd rejected the new settings; putting the old ones back" >&2
    if [ -n "$old" ]; then printf '%s\n' "$old" >"$conf"; else rm -f "$conf"; fi
    sshd -t
  fi
else
  echo "root has no SSH key installed: leaving SSH settings alone"
fi

say "Firewall: SSH in, nothing else"
ufw allow OpenSSH >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw --force enable >/dev/null
ufw status verbose | sed -n '1,12p'

say "Automatic security updates and fail2ban"
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=300 update -qq
apt-get -o DPkg::Lock::Timeout=300 install -y -qq unattended-upgrades fail2ban >/dev/null
cat >/etc/apt/apt.conf.d/20auto-upgrades <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT
# Restart by itself at 3:30 am Phoenix time when an update needs it (a kernel
# fix does nothing until the restart). The relay starts again on boot.
cat >/etc/apt/apt.conf.d/52paper-inbox <<'APT'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "10:30";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
// Node comes from NodeSource, which the stock settings don't cover.
Unattended-Upgrade::Origins-Pattern { "site=deb.nodesource.com"; };
APT
cat >/etc/fail2ban/jail.d/paper-inbox.local <<'F2B'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
F2B
systemctl enable --now unattended-upgrades fail2ban >/dev/null 2>&1
systemctl restart fail2ban
sleep 2
systemctl is-active unattended-upgrades fail2ban

say "File ownership"
# The code belongs to root, so the service (user "paper") can run it but never change it.
chown -R root:root /opt/paper-inbox
chmod -R go-w /opt/paper-inbox
install -d -m 700 -o root -g root /etc/paper-inbox
[ -f /etc/paper-inbox/env ] && chown root:root /etc/paper-inbox/env && chmod 600 /etc/paper-inbox/env
if [ -d /var/lib/paper-inbox ]; then
  chown -R paper:paper /var/lib/paper-inbox
  # A folder without its x bit locks the service out (the Daybook keeps its state in one).
  find /var/lib/paper-inbox -type d -exec chmod 700 {} +
  find /var/lib/paper-inbox -type f -exec chmod 600 {} +
fi
passwd -l paper >/dev/null 2>&1 || true

say "Service sandbox"
unit=/etc/systemd/system/paper-inbox.service
backup=""
if [ -f "$unit" ] && ! cmp -s "$here/paper-inbox.service" "$unit"; then
  backup="$unit.before-hardening"
  cp -p "$unit" "$backup"
fi
install -m 644 "$here/paper-inbox.service" "$unit"
systemctl daemon-reload
if systemctl is-enabled paper-inbox >/dev/null 2>&1; then
  systemctl restart paper-inbox
  before="$(systemctl show paper-inbox -p NRestarts --value)"
  sleep 25   # longer than RestartSec, so a crash loop shows up as a restart
  if systemctl is-active --quiet paper-inbox && [ "$(systemctl show paper-inbox -p NRestarts --value)" = "$before" ]; then
    echo "paper-inbox is running with the new sandbox"
  elif [ -n "$backup" ]; then
    echo "paper-inbox did not stay up; putting the previous unit back" >&2
    journalctl -u paper-inbox -n 15 --no-pager | sed -E 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+/<addr>/g' >&2
    cp -p "$backup" "$unit"
    systemctl daemon-reload
    systemctl restart paper-inbox
    sleep 10
    systemctl is-active paper-inbox
    exit 1
  else
    echo "paper-inbox is not running; see: journalctl -u paper-inbox -n 30" >&2
    exit 1
  fi
fi

say "Done. Before closing this terminal, check from a second one that 'ssh root@this-server' still works."
