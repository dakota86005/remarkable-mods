#!/usr/bin/env node
// Daybook: your calendar as a monthly planner book on the reMarkable.
// Run by daybook.timer on the server (see README.md):
//   node daybook/main.js                 one pass (print + deliver what changed)
//   node daybook/main.js archive 2026    bind 2026's books into "Daybook 2026", ink included
//   node daybook/main.js archive 2026-12 the same for one month, as a test copy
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
cfg.ink = { python: env.PYTHON || "/usr/bin/python3", wheels: env.DAYBOOK_PY || "/usr/local/share/daybook/py" };
const dir = env.DAYBOOK_STATE || "/var/lib/paper-inbox/daybook";

const { runOnce, loadState } = await import("./run.js");
const api = await remarkable(env.RM_DEVICE_TOKEN);
try {
  if (process.argv[2] === "archive") {
    const m = /^(\d{4})(?:-(\d{2}))?$/.exec(process.argv[3] || "");
    if (!m) throw new Error("say which year (2026) or month (2026-12) to archive");
    const { archiveYear } = await import("./archive.js");
    const r = await archiveYear({ cfg, api, dir, state: loadState(`${dir}/state.json`), year: +m[1], only: m[2] ? +m[2] : null, log });
    console.log(r.id ? `RESULT: put "${r.name}" in your Daybook folder (${r.months.map((x) => `${x.m}: ${x.inked} pages with ink`).join(", ")})`
      : "RESULT: no monthly books found for that year");
  } else {
    const res = await runOnce({ cfg, api, dir, log });
    log(`done: ${res.map((r) => `${r.key} ${r.action}`).join(", ")}`);
  }
} catch (err) {
  log(`failed: ${err.message}`);
  console.log(`RESULT: FAILED: ${err.message}`);
  process.exitCode = 1;
}
