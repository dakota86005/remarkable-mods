// Check a Supernote Cloud login and save its token. Used by deploy/install.sh:
//   SUPERNOTE_ACCOUNT=... SUPERNOTE_PASSWORD=... TOKEN_OUT=/path node nomad/setup.mjs
import { writeFileSync } from "node:fs";
import { supernote, listNotes } from "./supernote.js";

const { SUPERNOTE_ACCOUNT: account, SUPERNOTE_PASSWORD: password, TOKEN_OUT: out } = process.env;
const sn = supernote();
try {
  await sn.login(account, password);
  const notes = await listNotes(sn);
  if (out) writeFileSync(out, sn.token, { mode: 0o600 });
  const folders = new Set(notes.map((n) => n.path.join("/")).filter(Boolean));
  console.log(`Supernote Cloud: logged in, ${notes.length} notebook(s) in ${folders.size + 1} folder(s).`);
} catch (err) {
  console.error(`Supernote Cloud login failed: ${err.message}`);
  if (err.verification) console.error("Supernote asked for a verification code. Tell Claude the exact message above.");
  process.exit(1);
}
