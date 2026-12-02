#!/usr/bin/env node
// One-time setup for the Paper Inbox relay, run on your Mac from relay/inbox:
//
//   npm install
//   npm run setup
//
// It signs you in to Cloudflare (a browser window opens), makes the KV store,
// deploys the Worker, and stores three secrets in Cloudflare: your sender
// list, a reMarkable cloud token, and a read key for the tablet. No secret is
// printed or written into the repo. Run it again any time to change the
// sender list; it skips steps that are already done.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createInterface } from "node:readline/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { register } from "rmapi-js";

const here = join(dirname(fileURLToPath(import.meta.url)), "..");
const tomlPath = join(here, "wrangler.toml");
const tabletPath = join(here, "tablet-relay.json");
const rl = createInterface({ input: process.stdin, output: process.stdout });

function wrangler(args, { input, quiet } = {}) {
  const r = spawnSync("npx", ["wrangler", ...args], {
    cwd: here,
    input,
    encoding: "utf8",
    stdio: [input === undefined ? "inherit" : "pipe", quiet ? "pipe" : "pipe", "pipe"],
  });
  const out = (r.stdout || "") + (r.stderr || "");
  if (!quiet) process.stdout.write(out.replace(/^/gm, "    "));
  if (r.status !== 0) throw new Error(`wrangler ${args[0]} failed`);
  return out;
}

function putSecret(name, value) {
  wrangler(["secret", "put", name], { input: value + "\n", quiet: true });
  console.log(`  ✓ ${name} saved in Cloudflare`);
}

async function ask(q) {
  return (await rl.question(q)).trim();
}

async function main() {
  console.log("\nPaper Inbox relay setup\n");

  // 1. Cloudflare sign-in
  console.log("1. Cloudflare sign-in");
  const who = spawnSync("npx", ["wrangler", "whoami"], { cwd: here, encoding: "utf8" });
  if (!/You are logged in/i.test((who.stdout || "") + (who.stderr || ""))) {
    console.log("  A browser window will open; approve Wrangler there.");
    spawnSync("npx", ["wrangler", "login"], { cwd: here, stdio: "inherit" });
  } else {
    console.log("  ✓ already signed in");
  }

  // 2. KV store
  console.log("\n2. Storage for arrivals and retries");
  let toml = readFileSync(tomlPath, "utf8");
  if (toml.includes("REPLACE_WITH_KV_ID")) {
    const out = wrangler(["kv", "namespace", "create", "INBOX"], { quiet: true });
    const id = (out.match(/id\s*=\s*"([0-9a-f]{32})"/) || out.match(/"id":\s*"([0-9a-f]{32})"/) || [])[1];
    if (!id) throw new Error("couldn't read the new KV id from wrangler:\n" + out);
    toml = toml.replace("REPLACE_WITH_KV_ID", id);
    writeFileSync(tomlPath, toml);
    console.log("  ✓ made (its id is now in wrangler.toml; that id isn't secret)");
  } else {
    console.log("  ✓ already made");
  }

  // 3. Deploy
  console.log("\n3. Deploying the Worker");
  const deployed = wrangler(["deploy"], { quiet: true });
  const url = (deployed.match(/https:\/\/[a-z0-9.-]+\.workers\.dev/) || [])[0] || "";
  console.log("  ✓ deployed" + (url ? " at " + url : ""));

  // 4. Senders
  console.log("\n4. Who may send");
  const senders = await ask(
    "  Email addresses allowed to send, separated by commas\n  (leave empty to keep the current list): ",
  );
  if (senders) {
    const list = senders
      .split(/[\s,;]+/)
      .map((s) => s.toLowerCase())
      .filter((s) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(s));
    if (!list.length) throw new Error("no valid addresses given");
    putSecret("ALLOWED_SENDERS", list.join(","));
  }

  // 5. reMarkable
  console.log("\n5. reMarkable cloud");
  const code = await ask(
    "  Open https://my.remarkable.com/device/browser/connect , get a one-time code,\n" +
      "  and type it here (leave empty to keep the current connection): ",
  );
  if (code) {
    const token = await register(code.replace(/\s+/g, ""));
    putSecret("RM_DEVICE_TOKEN", token);
    console.log("  It appears in your reMarkable account as a connected browser; remove it there to cut the relay off.");
  }

  // 6. Tablet read key
  console.log("\n6. Read key for the tablet");
  if (!existsSync(tabletPath) || (await ask("  Make a new read key? (y/N) ")).toLowerCase() === "y") {
    const key = randomBytes(24).toString("base64url");
    putSecret("READ_KEY", key);
    writeFileSync(tabletPath, JSON.stringify({ url, key }, null, 2) + "\n", { mode: 0o600 });
    console.log(`  ✓ wrote ${tabletPath} (git ignores it).`);
    console.log("    Copy it to the tablet as /home/root/.local/share/inbox/relay.json (reManager's file view works).");
  } else {
    console.log("  ✓ keeping the current key");
  }

  // 7. The address itself
  const suggestion = "paper-" + randomBytes(3).toString("hex");
  console.log(`
7. Last step, in the Cloudflare dashboard:
   your domain → Email → Email Routing → Routing rules → Create address
     Custom address:  ${suggestion}   (or any hard-to-guess name you like)
     Action:          Send to a Worker
     Destination:     paper-inbox
   Then email a PDF from an allowed address to ${suggestion}@<your domain>.
`);
  rl.close();
}

main().catch((err) => {
  console.error("\nSetup stopped: " + (err && err.message ? err.message : err));
  rl.close();
  process.exit(1);
});
