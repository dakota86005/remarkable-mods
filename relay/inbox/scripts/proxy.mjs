#!/usr/bin/env node
// Deploys the pass-through proxy (proxy/worker.js) to your free Cloudflare
// account and prints the two script properties the Apps Script needs.
// Run from relay/inbox:  npm run proxy
// A browser window opens to sign in to Cloudflare the first time. On the very
// first deploy Cloudflare asks you to pick a workers.dev name; any name works.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";

const cwd = new URL("../proxy/", import.meta.url).pathname;
const wrangler = (args, opts = {}) => spawnSync("npx", ["wrangler", ...args], { cwd, encoding: "utf8", ...opts });

const who = wrangler(["whoami"]);
if (!/You are logged in/i.test((who.stdout || "") + (who.stderr || ""))) {
  const r = wrangler(["login"], { stdio: "inherit" });
  if (r.status !== 0) process.exit(1);
}

const deployed = wrangler(["deploy"], { stdio: ["inherit", "pipe", "inherit"] });
process.stdout.write(deployed.stdout || "");
if (deployed.status !== 0) process.exit(1);
const url = ((deployed.stdout || "").match(/https:\/\/[a-z0-9.-]+\.workers\.dev/) || [])[0];

const key = randomBytes(24).toString("base64url");
const put = wrangler(["secret", "put", "PROXY_KEY"], { input: key + "\n", stdio: ["pipe", "pipe", "pipe"] });
if (put.status !== 0) {
  console.error(put.stdout + put.stderr);
  process.exit(1);
}

console.log(`
Proxy is live. In the Apps Script project, Project Settings → Script properties, add:

  RM_PROXY_URL   ${url || "(the https://…workers.dev address printed above)"}
  RM_PROXY_KEY   ${key}

Treat the key like a password. Then run checkConnection in the editor.
`);
