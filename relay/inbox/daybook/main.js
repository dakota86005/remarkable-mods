#!/usr/bin/env node
// Daybook: your calendar as a monthly planner book on the reMarkable.
// Run by daybook.timer on the server (see README.md):
//   node daybook/main.js            one pass (print + deliver what changed)
// Settings: /etc/paper-inbox/daybook.json (calendar links: keep it private),
// RM_DEVICE_TOKEN from /etc/paper-inbox/env.
import { readFileSync } from "node:fs";
import { remarkable } from "rmapi-js";

const env = process.env;
const log = (...a) => console.log(new Date().toISOString(), ...a);
const cfgPath = env.DAYBOOK_CONFIG || "/etc/paper-inbox/daybook.json";
let cfg;
try {
  cfg = JSON.parse(readFileSync(cfgPath, "utf8"));
} catch (err) {
  console.error(`can't read ${cfgPath}: ${err.message}`);
  process.exit(2);
}
if (!env.RM_DEVICE_TOKEN) {
  console.error("missing RM_DEVICE_TOKEN");
  process.exit(2);
}
// every date on the page is local to the Daybook's time zone
process.env.TZ = cfg.timeZone || "America/Phoenix";
cfg.typeset = { typst: env.TYPST || "/usr/local/bin/typst", fonts: env.DAYBOOK_FONTS || "/usr/local/share/daybook/fonts" };

const { runOnce } = await import("./run.js");
const api = await remarkable(env.RM_DEVICE_TOKEN);
try {
  const res = await runOnce({ cfg, api, dir: env.DAYBOOK_STATE || "/var/lib/paper-inbox/daybook", log });
  log(`done: ${res.map((r) => `${r.key} ${r.action}`).join(", ")}`);
} catch (err) {
  log(`failed: ${err.message}`);
  process.exitCode = 1;
}
