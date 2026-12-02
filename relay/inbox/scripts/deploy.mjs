#!/usr/bin/env node
// Builds Paper Inbox and pushes it to your Google account as an Apps Script
// project, using Google's own clasp tool. Run from relay/inbox:
//
//   npm install
//   npm run deploy
//
// The first run opens a browser to sign in to Google and makes a new project
// called "Paper Inbox"; later runs update that same project. Nothing secret is
// stored in the repo: clasp keeps your sign-in in ~/.clasprc.json and the
// project id in .clasp.json (git ignores it).
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, renameSync } from "node:fs";

function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { stdio: "inherit", ...opts });
  if (r.status !== 0) {
    console.error(`\n${cmd} ${args.join(" ")} failed.`);
    process.exit(r.status || 1);
  }
}

const clasp = (...args) => run("npx", ["clasp", ...args]);

run("node", ["build.mjs"]);

const home = process.env.HOME || "";
if (!existsSync(`${home}/.clasprc.json`)) {
  console.log("\nSigning in to Google (a browser window opens)...");
  clasp("login");
}

if (!existsSync(".clasp.json")) {
  console.log("\nMaking the Apps Script project...");
  // clasp create writes its own appsscript.json into rootDir; ours wins on push
  if (existsSync("dist/appsscript.json")) renameSync("dist/appsscript.json", "dist/appsscript.keep");
  clasp("create", "--type", "standalone", "--title", "Paper Inbox", "--rootDir", "dist");
  renameSync("dist/appsscript.keep", "dist/appsscript.json");
}

console.log("\nUploading...");
clasp("push", "--force");

const id = JSON.parse(readFileSync(".clasp.json", "utf8")).scriptId;
console.log(`
Done. Open the project here:
  https://script.google.com/d/${id}/edit

Next, in that editor (see README.md, "First run"):
  1. Run setup, and allow access when Google asks.
  2. Add RM_CODE in Project Settings → Script properties, then run connectRemarkable.
`);
