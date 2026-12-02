#!/usr/bin/env node
// Paper Inbox relay, server edition. Watches Gmail for mail to you+paper@,
// files PDFs/EPUBs into the reMarkable Inbox, serves /arrivals for the tablet.
//
// Settings come from the environment (systemd: /etc/paper-inbox/env):
//   GMAIL_USER, GMAIL_APP_PASSWORD   your Gmail address and a Google app password
//   RM_DEVICE_TOKEN                  from `npm run probe -- <code>`
//   READ_KEY                         for the tablet's /arrivals requests
//   ALLOWED_SENDERS, ALIAS, INBOX_FOLDER, ARCHIVE   optional, as in README.md
//   STATE_FILE (default /var/lib/paper-inbox/state.json), PORT (default 8787)
import { connect } from "../src/cloud.js";
import { Store } from "./store.js";
import { makeConfig, runOnce } from "./relay.js";
import { gmail } from "./mailbox.js";
import { makeServer } from "./http.js";

const env = process.env;
const log = (...a) => console.log(new Date().toISOString(), ...a);
for (const k of ["GMAIL_USER", "GMAIL_APP_PASSWORD", "RM_DEVICE_TOKEN"]) {
  if (!env[k]) {
    console.error(`missing ${k}`);
    process.exit(2);
  }
}

const cfg = makeConfig(env);
const store = new Store(env.STATE_FILE || "/var/lib/paper-inbox/state.json");
makeServer({ store, readKey: env.READ_KEY }).listen(Number(env.PORT) || 8787, "127.0.0.1");
log(`watching mail to ${cfg.address}`);

let running = false;
let again = false;
async function pass(mailbox) {
  if (running) {
    again = true;
    return;
  }
  running = true;
  try {
    do {
      again = false;
      const n = await runOnce({ mailbox, connectCloud: () => connect(env.RM_DEVICE_TOKEN), store, cfg, log });
      if (n) log(`filed ${n}`);
    } while (again);
  } catch (err) {
    log("pass failed:", err && err.message ? err.message : err);
  } finally {
    running = false;
  }
}

// Stay connected with IDLE for instant arrivals; check every 5 minutes anyway
// (for retries), and reconnect with backoff whenever Gmail drops us.
async function session() {
  const mailbox = gmail({ user: env.GMAIL_USER, password: env.GMAIL_APP_PASSWORD, log });
  await mailbox.open();
  log("connected to Gmail");
  mailbox.onNewMail(() => setTimeout(() => pass(mailbox), 3000));
  const timer = setInterval(() => pass(mailbox), 5 * 60 * 1000);
  await pass(mailbox);
  await new Promise((resolve) => mailbox.client.once("close", resolve));
  clearInterval(timer);
  log("Gmail connection closed");
}

let delay = 5000;
for (;;) {
  const started = Date.now();
  try {
    await session();
  } catch (err) {
    log("Gmail session failed:", err && err.message ? err.message : err);
  }
  delay = Date.now() - started > 10 * 60 * 1000 ? 5000 : Math.min(delay * 2, 5 * 60 * 1000);
  await new Promise((r) => setTimeout(r, delay));
}
