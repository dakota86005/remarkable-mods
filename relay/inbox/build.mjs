// Bundles src/app.js and rmapi-js into one Apps Script file, dist/Code.js,
// plus the manifest. Apps Script calls plain top-level functions, so the
// bundle's exports are re-declared as globals at the end.
import { build } from "esbuild";
import { mkdirSync, readFileSync, writeFileSync, copyFileSync } from "node:fs";

const ENTRY_POINTS = ["checkMail", "setup", "connectRemarkable", "doGet"];

mkdirSync("dist", { recursive: true });
await build({
  entryPoints: ["src/app.js"],
  bundle: true,
  format: "iife",
  globalName: "PaperInbox",
  target: "es2020",
  minify: true,
  legalComments: "none",
  outfile: "dist/bundle.js",
  logLevel: "warning",
});

const bundle = readFileSync("dist/bundle.js", "utf8");
const stubs = ENTRY_POINTS.map((n) => `function ${n}(e) { return PaperInbox.${n}(e); }`).join("\n");
const header = "// Paper Inbox for reMarkable. Built from relay/inbox in dakota86005/remarkable-mods; edit the source there, not this file.\n";
writeFileSync("dist/Code.js", header + bundle + "\n" + stubs + "\n");
copyFileSync("appsscript.json", "dist/appsscript.json");
console.log(`dist/Code.js ${(Buffer.byteLength(bundle) / 1024).toFixed(0)} KB`);
