// Daybook ink test: does handwriting survive when the PDF under it is swapped?
//
// The monthly Daybook would refresh each book by uploading a new PDF into the
// same document while keeping its page list, so the ink (stored per page id in
// <doc>/<page>.rm) stays where it was written. This script proves that on one
// throwaway document, through the same reMarkable cloud the Inbox relay uses.
//
//   node daybook-inktest.mjs create    upload "Daybook ink test" (3 pages, version 1)
//   (write in the box on each page on the tablet, close the document, let it sync)
//   node daybook-inktest.mjs check     page ids, which pages carry ink, nothing changed
//   node daybook-inktest.mjs swap      swap in version 2 (5 pages); ink should stay put
//   node daybook-inktest.mjs restore   put the document back exactly as before the swap
//   node daybook-inktest.mjs cleanup   move the test document to the trash
//
// Needs RM_DEVICE_TOKEN (the relay's /etc/paper-inbox/env). Prints no event or
// personal data. State (document id, pre-swap entry) in $INKTEST_DIR.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const NAME = "Daybook ink test";
const ROOT_LIST = "root";

// ---------------------------------------------------------------- the PDF

// Paper Pro screen, 1620 x 2160 px at 229 ppi, in points.
const W = 509;
const H = 679;

const esc = (s) => s.replace(/[\\()]/g, (c) => "\\" + c);

export function makePdf(version, pages) {
  const objs = [];
  const add = (s) => objs.push(s) && objs.length;
  const catalog = add(null);
  const pagesObj = add(null);
  const font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>");
  const kids = [];
  for (let p = 1; p <= pages; p++) {
    const lines = [
      ["Daybook ink test", 22, 60, H - 80],
      [`Page ${p} of ${pages}  ·  version ${version}`, 14, 60, H - 108],
      version === 1
        ? ["Write the number " + p + " inside the box, then close this document.", 11, 60, H - 140]
        : ["If your " + p + " is still inside the box, the ink survived the swap.", 11, 60, H - 140],
    ];
    if (version > 1 && p > 3) lines[2] = ["A new page, added by the swap. It should be blank.", 11, 60, H - 140];
    let s = "0.33 G 1.5 w 60 300 389 200 re S\n0 g\n";
    for (const [t, size, x, y] of lines) s += `BT /F1 ${size} Tf ${x} ${y} Td (${esc(t.replace("·", "-"))}) Tj ET\n`;
    // version 2 shifts a line of text under the box so the change is visible
    if (version > 1) s += `BT /F1 11 Tf 60 270 Td (${esc("Printed by the swap.")}) Tj ET\n`;
    const content = add(`<< /Length ${Buffer.byteLength(s)} >>\nstream\n${s}endstream`);
    kids.push(add(`<< /Type /Page /Parent ${pagesObj} 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /Font << /F1 ${font} 0 R >> >> /Contents ${content} 0 R >>`));
  }
  objs[catalog - 1] = `<< /Type /Catalog /Pages ${pagesObj} 0 R >>`;
  objs[pagesObj - 1] = `<< /Type /Pages /Kids [${kids.map((k) => k + " 0 R").join(" ")}] /Count ${kids.length} >>`;
  let out = "%PDF-1.4\n";
  const offsets = [];
  objs.forEach((o, i) => {
    offsets.push(Buffer.byteLength(out));
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = Buffer.byteLength(out);
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (const o of offsets) out += String(o).padStart(10, "0") + " 00000 n \n";
  out += `trailer\n<< /Size ${objs.length + 1} /Root ${catalog} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return new Uint8Array(Buffer.from(out, "latin1"));
}

// ---------------------------------------------------------- the page list

// Extend a document's .content so it covers `total` PDF pages. Existing pages
// keep their ids (their ink is filed under them); new pages are appended after
// the last one and point at the new PDF pages.
export function growContent(content, total, sizeInBytes) {
  const c = structuredClone(content);
  c.sizeInBytes = String(sizeInBytes);
  if (c.cPages && Array.isArray(c.cPages.pages)) {
    const pages = c.cPages.pages;
    const known = c.cPages.original?.value ?? c.originalPageCount ?? pages.length;
    const last = pages[pages.length - 1];
    const stamp = last?.idx?.timestamp || "1:2";
    let idx = last?.idx?.value || "a";
    for (let i = known; i < total; i++) {
      idx += "n"; // sorts after everything before it
      pages.push({ id: randomUUID(), idx: { timestamp: stamp, value: idx }, redir: { timestamp: stamp, value: i } });
    }
    c.cPages.original = { timestamp: c.cPages.original?.timestamp || stamp, value: total };
    c.originalPageCount = total;
    c.pageCount = pages.filter((p) => p.deleted === undefined).length;
  } else {
    // never opened on a tablet: the upload's placeholder list (one page)
    const pages = Array.isArray(c.pages) ? c.pages : [];
    const map = Array.isArray(c.redirectionPageMap) ? c.redirectionPageMap : pages.map((_, i) => i);
    for (let i = pages.length; i < total; i++) {
      pages.push(randomUUID());
      map.push(i);
    }
    c.pages = pages;
    c.redirectionPageMap = map;
    c.originalPageCount = total;
    c.pageCount = pages.length;
  }
  return c;
}

export function pageIds(content) {
  if (content.cPages?.pages) return content.cPages.pages.filter((p) => p.deleted === undefined).map((p) => p.id);
  return content.pages || [];
}

// ------------------------------------------------------------- the cloud

async function findDoc(api, id) {
  const [rootHash, generation, schemaVersion] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: ROOT_LIST, hash: rootHash });
  const index = entries.findIndex((e) => e.id === id);
  return { entries, index, entry: entries[index], generation, schemaVersion };
}

async function readDoc(api, entry) {
  const { entries } = await api.raw.getEntries(entry);
  const contentEntry = entries.find((e) => e.id.endsWith(".content"));
  const metaEntry = entries.find((e) => e.id.endsWith(".metadata"));
  const content = JSON.parse(await api.raw.getText(contentEntry));
  const meta = JSON.parse(await api.raw.getText(metaEntry));
  return { files: entries, content, meta };
}

async function writeRoot(api, entries, generation) {
  const root = await api.raw.putEntries(ROOT_LIST, entries, 4);
  await root[Symbol.asyncDispose](); // waits for the upload to land
  await api.raw.putRootHash(root.hash, generation, true);
}

function describe(doc) {
  const ids = pageIds(doc.content);
  const inked = new Set(doc.files.filter((f) => f.id.endsWith(".rm")).map((f) => f.id.split("/").pop().replace(/\.rm$/, "")));
  return {
    name: doc.meta.visibleName,
    openedOnTablet: Boolean(doc.content.cPages),
    pdfPages: doc.content.cPages?.original?.value ?? doc.content.originalPageCount,
    pages: ids.map((id, i) => `page ${i + 1}: ${inked.has(id) ? "ink" : "blank"} (${id.slice(0, 8)})`),
    inkedPages: ids.filter((id) => inked.has(id)).length,
  };
}

export async function run(cmd, { api, dir, log = console.log }) {
  mkdirSync(dir, { recursive: true });
  const statePath = join(dir, "state.json");
  let state = {};
  try {
    state = JSON.parse(readFileSync(statePath, "utf8"));
  } catch {}
  const save = () => writeFileSync(statePath, JSON.stringify(state, null, 2));

  if (cmd === "create") {
    const ref = await api.putPdf(NAME, makePdf(1, 3), { parent: "" });
    state = { id: ref.id };
    save();
    log(`RESULT: created "${NAME}" in My files. On the tablet: open it, write 1, 2, 3 in the boxes, close it, wait a minute for sync, then run check.`);
    return state;
  }
  if (!state.id) throw new Error("no test document yet: run create first");
  const found = await findDoc(api, state.id);
  if (!found.entry) throw new Error("the test document is gone from the cloud");

  if (cmd === "check") {
    const info = describe(await readDoc(api, found.entry));
    log(JSON.stringify(info, null, 2));
    log(`RESULT: ${info.inkedPages} of ${info.pages.length} pages carry ink; ${info.openedOnTablet ? "opened on tablet" : "NOT yet opened on tablet"}.`);
    return info;
  }

  if (cmd === "swap") {
    const doc = await readDoc(api, found.entry);
    const before = describe(doc);
    if (!before.openedOnTablet) log("note: the tablet hasn't opened this document yet; the test means more after writing on it.");
    const pdf = makePdf(2, 5);
    const content = growContent(doc.content, 5, pdf.length);
    const meta = { ...doc.meta, lastModified: String(Date.now()) };
    const files = [...doc.files];
    const id = state.id;
    const enc = (o) => new TextEncoder().encode(JSON.stringify(o));
    const uploads = [
      await api.raw.putFile(`${id}.pdf`, pdf),
      await api.raw.putFile(`${id}.content`, enc(content)),
      await api.raw.putFile(`${id}.metadata`, enc(meta)),
    ];
    for (const e of uploads) {
      await e[Symbol.asyncDispose](); // waits for the upload to land, throws if it failed
      const i = files.findIndex((f) => f.id === e.id);
      if (i === -1) files.push(e);
      else files[i] = e;
    }
    const newEntry = await api.raw.putEntries(id, files, found.schemaVersion);
    await newEntry[Symbol.asyncDispose]();
    state.before = found.entry; // the whole pre-swap document, for restore
    save();
    found.entries[found.index] = newEntry;
    await writeRoot(api, found.entries, found.generation);
    const after = describe(await readDoc(api, newEntry));
    log(JSON.stringify({ before, after }, null, 2));
    log(`RESULT: swapped in version 2 (5 pages). Ink files kept: ${after.inkedPages} of ${before.inkedPages}. On the tablet: sync, open "${NAME}" and look at pages 1-5.`);
    return { before, after };
  }

  if (cmd === "restore") {
    if (!state.before) throw new Error("nothing to restore: no swap recorded");
    found.entries[found.index] = state.before;
    await writeRoot(api, found.entries, found.generation);
    delete state.before;
    save();
    log("RESULT: restored the test document to how it was before the swap.");
    return;
  }

  if (cmd === "cleanup") {
    await api.delete({ id: state.id, hash: found.entry.hash }, true); // refresh: we wrote the root ourselves
    log(`RESULT: moved "${NAME}" to the trash.`);
    return;
  }
  throw new Error(`unknown step: ${cmd}`);
}

// ------------------------------------------------------------------- CLI

if (import.meta.url === `file://${process.argv[1]}`) {
  const cmd = process.argv[2];
  const { remarkable } = await import(process.env.RMAPI_JS || "rmapi-js");
  if (!process.env.RM_DEVICE_TOKEN) throw new Error("RM_DEVICE_TOKEN is not set");
  const api = await remarkable(process.env.RM_DEVICE_TOKEN);
  try {
    await run(cmd, { api, dir: process.env.INKTEST_DIR || "/root/daybook-inktest" });
  } catch (err) {
    console.log(`RESULT: FAILED: ${err.message}`);
    process.exitCode = 1;
  }
}
