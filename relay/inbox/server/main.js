#!/usr/bin/env node
// Paper Inbox relay, server edition. Watches Gmail for mail to you+paper@,
// files PDFs/EPUBs into the reMarkable Inbox, serves /arrivals for the tablet.
//
// Settings come from the environment (systemd: /etc/paper-inbox/env):
//   GMAIL_USER, GMAIL_APP_PASSWORD   your Gmail address and a Google app password
//   RM_DEVICE_TOKEN                  from `npm run probe -- <code>`
//   READ_KEY                         for the tablet's /arrivals requests
//   ALLOWED_SENDERS, ALIAS, INBOX_FOLDER, ARCHIVE   optional, as in README.md
//   MAX_BYTES, MAX_MESSAGE_BYTES     optional size limits
//   STATE_FILE (default /var/lib/paper-inbox/state.json), PORT (default 8787)
import { connect } from "../src/cloud.js";
import { Store } from "./store.js";
import { makeConfig, runOnce } from "./relay.js";
import { gmail, watch } from "./mailbox.js";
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

const creds = { user: env.GMAIL_USER, password: env.GMAIL_APP_PASSWORD };
const PASS_LIMIT = 4 * 60 * 1000;

// One check of the mailbox on a fresh connection, never two at once, and never
// longer than PASS_LIMIT: a stuck check is cut off so the next one can run.
let running = false;
let again = false;
async function check(reason) {
  const mailbox = gmail(creds);
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => {
      mailbox.abort();
      reject(new Error("check took over 4 minutes; cut off"));
    }, PASS_LIMIT);
  });
  try {
    await Promise.race([
      (async () => {
        await mailbox.open();
        const n = await runOnce({ mailbox, connectCloud: () => connect(env.RM_DEVICE_TOKEN), store, cfg, log });
        log(`check (${reason}): ${n} filed`);
      })(),
      limit,
    ]);
  } finally {
    clearTimeout(timer);
    await mailbox.close();
  }
}

async function pass(reason) {
  if (running) {
    again = true;
    return;
  }
  running = true;
  try {
    do {
      again = false;
      try {
        await check(reason);
      } catch (err) {
        log("check failed:", err && err.message ? err.message : err);
      }
    } while (again);
  } finally {
    running = false;
  }
}

// Every 5 minutes no matter what (retries, and a backstop if alerts stop).
setInterval(() => pass("timer"), 5 * 60 * 1000);
pass("start");

// Instant arrivals: a second connection waits for new mail and triggers a
// check. Reconnect with backoff whenever Gmail drops it.
let delay = 5000;
for (;;) {
  const started = Date.now();
  try {
    log("watching the inbox for new mail");
    await watch(creds, () => setTimeout(() => pass("new mail"), 3000));
    log("inbox watch closed");
  } catch (err) {
    log("inbox watch failed:", err && err.message ? err.message : err);
  }
  delay = Date.now() - started > 10 * 60 * 1000 ? 5000 : Math.min(delay * 2, 5 * 60 * 1000);
  await new Promise((r) => setTimeout(r, delay));
}
