// Bundles src/app.js and rmapi-js into one Apps Script file, dist/Code.js,
// plus the manifest. Apps Script calls plain top-level functions, so the
// bundle's exports are re-declared as globals at the end.
import { build } from "esbuild";
import { parse } from "acorn";
import { mkdirSync, readFileSync, rmSync, writeFileSync, copyFileSync } from "node:fs";

const ENTRY_POINTS = ["checkMail", "setup", "connectRemarkable", "checkConnection", "doGet"];

// clasp uploads every file in dist/, so only Code.js and the manifest live there.
rmSync("dist", { recursive: true, force: true });
mkdirSync("dist", { recursive: true });
mkdirSync("build", { recursive: true });
await build({
  entryPoints: ["src/app.js"],
  bundle: true,
  format: "iife",
  globalName: "PaperInbox",
  // Apps Script's upload parser rejects async generators, private class fields
  // and other newer syntax that its V8 would run, so lower everything.
  target: "es2017",
  supported: { "async-generator": false, "class-private-field": false, "class-private-method": false, "class-private-accessor": false, "class-static-blocks": false },
  minify: true,
  legalComments: "none",
  outfile: "build/bundle.js",
  logLevel: "warning",
});

const bundle = readFileSync("build/bundle.js", "utf8");
const stubs = ENTRY_POINTS.map((n) => `function ${n}(e) { return PaperInbox.${n}(e); }`).join("\n");
const header = "// Paper Inbox for reMarkable. Built from relay/inbox in dakota86005/remarkable-mods; edit the source there, not this file.\n";
const code = header + bundle + "\n" + stubs + "\n";
// Guard: Apps Script refuses to save syntax newer than this (it rejected an
// async generator in the first deploy), so fail the build instead of the push.
try {
  parse(code, { ecmaVersion: 2017 });
} catch (err) {
  console.error("dist/Code.js uses syntax newer than ES2017: " + err.message);
  process.exit(1);
}
writeFileSync("dist/Code.js", code);
copyFileSync("appsscript.json", "dist/appsscript.json");
console.log(`dist/Code.js ${(Buffer.byteLength(bundle) / 1024).toFixed(0)} KB`);
