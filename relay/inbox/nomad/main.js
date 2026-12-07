// Paper Nomad: keeps a "Nomad" folder on the reMarkable in step with the
// Supernote Nomad's notebooks in Supernote Cloud. Runs as a service on the
// droplet next to the inbox relay (see deploy/).
//
// Settings (/etc/paper-nomad/env):
//   RM_DEVICE_TOKEN       the relay's reMarkable login (copied by install.sh)
//   SUPERNOTE_ACCOUNT     Supernote Cloud email
//   SUPERNOTE_PASSWORD    Supernote Cloud password (to log in again when the saved login expires)
//   POLL_MINUTES          how often to look (default 5)
// State: $STATE_DIRECTORY (/var/lib/paper-nomad): state.json, supernote-token,
// text/<notebook>.json (the Nomad's own recognised text, for later use).
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { remarkable } from "rmapi-js";
import * as rm6 from "../node_modules/rmapi-js/dist/rm6.js";
import { parseRm } from "../node_modules/rmapi-js/dist/raw.js";
import { supernote } from "./supernote.js";
import { emptyState, syncOnce } from "./sync.js";

const env = process.env;
const dir = env.STATE_DIRECTORY || "/var/lib/paper-nomad";
const minutes = Math.max(1, Number(env.POLL_MINUTES || 5));
for (const k of ["RM_DEVICE_TOKEN", "SUPERNOTE_ACCOUNT"]) {
  if (!env[k]) { console.error(`${k} is not set (run nomad/deploy/install.sh)`); process.exit(2); }
}
mkdirSync(join(dir, "text"), { recursive: true });
const rm = { ...rm6, parseRm };
const log = (s) => console.log(s);

const readOr = (p, d) => { try { return readFileSync(p, "utf8"); } catch { return d; } };
const writeAtomic = (p, s) => { writeFileSync(p + ".tmp", s, { mode: 0o600 }); renameSync(p + ".tmp", p); };
const tokenPath = join(dir, "supernote-token");
const statePath = join(dir, "state.json");

const sn = supernote({ token: readOr(tokenPath, "").trim() });
async function login() {
  if (!env.SUPERNOTE_PASSWORD) throw new Error("Supernote login expired and no SUPERNOTE_PASSWORD is saved: run nomad/deploy/install.sh again");
  await sn.login(env.SUPERNOTE_ACCOUNT, env.SUPERNOTE_PASSWORD);
  writeAtomic(tokenPath, sn.token);
  log("logged in to Supernote Cloud");
}

function saveText(n, conv) {
  const pages = conv.pages.map((p) => ({ id: p.id, text: p.text, recognition: p.recognition }));
  writeAtomic(join(dir, "text", `${n.id}.json`), JSON.stringify({ title: n.title, path: n.path, pages }));
}

let api = null;
async function once() {
  const state = JSON.parse(readOr(statePath, "null")) || emptyState();
  api ??= await remarkable(env.RM_DEVICE_TOKEN);
  if (!sn.token) await login();
  let res;
  try {
    res = await syncOnce({ sn, api, rm, state, log, saveText });
  } catch (err) {
    if (!err.auth) throw err;
    await login();
    res = await syncOnce({ sn, api, rm, state, log, saveText });
  }
  writeAtomic(statePath, JSON.stringify(state));
  if (res.changed) log(`synced: ${res.changed} notebook(s) written, ${res.notes} on the Nomad`);
}

let failures = 0;
for (;;) {
  try {
    await once();
    failures = 0;
  } catch (err) {
    failures++;
    api = null;
    log(`run failed (${failures}): ${err.message}`);
    if (err.verification) log("Supernote wants a verification code: run nomad/deploy/install.sh again");
  }
  // back off on repeated failures, up to an hour
  const wait = Math.min(60, minutes * 2 ** Math.min(failures, 4));
  await new Promise((r) => setTimeout(r, wait * 60_000));
}
