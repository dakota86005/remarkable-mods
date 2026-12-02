#!/usr/bin/env node
// Diagnose a refused pairing code from your Mac: sends the same request the
// Apps Script makes and prints reMarkable's answer. The code is used up only if
// it works, in which case the token is printed for the RM_DEVICE_TOKEN property.
//   npm run probe -- abcdefgh
import { register } from "rmapi-js";

const code = (process.argv[2] || "").replace(/\s+/g, "");
if (code.length !== 8) {
  console.error("usage: npm run probe -- <8-letter code from my.remarkable.com/device/browser/connect>");
  process.exit(1);
}
try {
  const token = await register(code, { deviceDesc: "browser-chrome" });
  console.log("reMarkable accepted the code. In the Apps Script project, add a script property");
  console.log("RM_DEVICE_TOKEN with this value (it's a password, so don't share it):\n");
  console.log(token);
} catch (err) {
  console.error(`reMarkable refused: ${err.status || ""} ${err.statusText || ""} ${err.body || err.message || err}`);
  process.exit(1);
}
