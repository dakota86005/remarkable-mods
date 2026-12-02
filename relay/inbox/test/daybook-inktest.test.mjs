// Daybook ink test script against rmapi-js 15's in-memory cloud.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { remarkable } from "rmapi-js";
import { run, growContent, makePdf, pageIds } from "../scripts/daybook-inktest.mjs";

function world() {
  const cloud = new FakeCloud();
  const hosts = testHosts();
  const REAL = {
    "https://webapp-prod.cloud.remarkable.engineering": hosts.authHost,
    "https://eu.tectonic.remarkable.com": hosts.rawHost,
    "https://internal.cloud.remarkable.com": hosts.uploadHost,
  };
  globalThis.fetch = async (url, init) => {
    url = String(url);
    for (const [r, t] of Object.entries(REAL)) if (url.startsWith(r)) url = t + url.slice(r.length);
    return cloud.fetch(url, init);
  };
  return cloud;
}

// what the tablet does on first open + writing on pages 1 and 3
async function tabletWrites(api, id) {
  const [root, gen, schema] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const i = entries.findIndex((e) => e.id === id);
  const { entries: files } = await api.raw.getEntries(entries[i]);
  const ce = files.findIndex((f) => f.id.endsWith(".content"));
  const content = JSON.parse(await api.raw.getText(files[ce]));
  const ids = ["p1", "p2", "p3"].map((s) => s.padEnd(8, "0") + "-0000-4000-8000-000000000000");
  content.cPages = {
    lastOpened: { timestamp: "1:1", value: ids[0] },
    original: { timestamp: "1:1", value: 3 },
    pages: ids.map((id, k) => ({ id, idx: { timestamp: "1:2", value: ["ba", "bb", "bc"][k] }, redir: { timestamp: "1:2", value: k } })),
    uuids: [{ first: "x", second: 1 }],
  };
  content.pageCount = 3; content.originalPageCount = 3;
  delete content.pages; delete content.redirectionPageMap;
  const enc = (s) => new TextEncoder().encode(s);
  const c = await api.raw.putFile(`${id}.content`, enc(JSON.stringify(content)));
  const r1 = await api.raw.putFile(`${id}/${ids[0]}.rm`, enc("ink-1"));
  const r3 = await api.raw.putFile(`${id}/${ids[2]}.rm`, enc("ink-3"));
  files[ce] = c; files.push(r1, r3);
  for (const e of [c, r1, r3]) await e[Symbol.asyncDispose]();
  const doc = await api.raw.putEntries(id, files, schema);
  await doc[Symbol.asyncDispose]();
  entries[i] = doc;
  const rootE = await api.raw.putEntries("root", entries, 4);
  await rootE[Symbol.asyncDispose]();
  await api.raw.putRootHash(rootE.hash, gen);
  return ids;
}

test("pdf has the asked page count", () => {
  const s = Buffer.from(makePdf(2, 5)).toString("latin1");
  assert.match(s, /\/Count 5 /);
  assert.ok(s.startsWith("%PDF-1.4") && s.trimEnd().endsWith("%%EOF"));
});

test("growContent keeps ids and appends after the last page", () => {
  const c = { cPages: { original: { timestamp: "1:1", value: 3 }, pages: [{ id: "a", idx: { timestamp: "1:2", value: "ba" }, redir: { timestamp: "1:2", value: 0 } }, { id: "b", idx: { timestamp: "1:2", value: "bb" }, redir: { timestamp: "1:2", value: -1 } }, { id: "c", idx: { timestamp: "1:2", value: "bc" }, redir: { timestamp: "1:2", value: 1 } }, { id: "d", idx: { timestamp: "1:2", value: "bd" }, redir: { timestamp: "1:2", value: 2 } }] } };
  const g = growContent(c, 5, 10);
  assert.deepEqual(pageIds(g).slice(0, 4), ["a", "b", "c", "d"]);
  assert.equal(pageIds(g).length, 6);
  assert.deepEqual(g.cPages.pages.slice(4).map((p) => p.redir.value), [3, 4]);
  const idx = g.cPages.pages.map((p) => p.idx.value);
  assert.deepEqual([...idx].sort(), idx);
  assert.equal(g.cPages.original.value, 5);
  assert.equal(g.pageCount, 6);
});

test("create, tablet writes, swap keeps ink, restore, cleanup", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "ink-"));
  const log = () => {};
  const { id } = await run("create", { api, dir, log });
  const ids = await tabletWrites(api, id);
  const info = await run("check", { api, dir, log });
  assert.equal(info.inkedPages, 2);
  const { before, after } = await run("swap", { api, dir, log });
  assert.equal(after.pages.length, 5);
  assert.equal(after.inkedPages, 2);
  assert.equal(after.pdfPages, 5);
  assert.ok(after.pages[0].includes(ids[0].slice(0, 8)) && after.pages[2].includes("ink"));
  const items = cloud.items().filter((i) => i.kind === "document");
  assert.equal(items.length, 1);
  await run("restore", { api, dir, log });
  const back = await run("check", { api, dir, log });
  assert.deepEqual(back.pages, before.pages);
  await run("cleanup", { api, dir, log });
});
