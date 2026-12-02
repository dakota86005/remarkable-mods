// Server edition: real MIME (postal-mime), the real rmapi-js 14 client talking
// to rmapi-js 15's in-memory reMarkable cloud through fetch, a fake Gmail.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { connect } from "../src/cloud.js";
import { Store } from "../server/store.js";
import { FILED, REFUSED, makeConfig, runOnce, searchQuery } from "../server/relay.js";
import { makeServer } from "../server/http.js";

const realFetch = globalThis.fetch;
const ME = "dakota@gmail.com";
const PLUS = "dakota+paper@gmail.com";
const PDF = new TextEncoder().encode("%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n");
const NOT_PDF = new TextEncoder().encode("hello");

function world({ folders = [], env = {} } = {}) {
  const cloud = new FakeCloud();
  const ids = {};
  for (const [n, p] of folders) {
    ids[n] = cloud.newItemId();
    cloud.seeding().folder(ids[n], n, p ? ids[p] : "").put();
  }
  const hosts = testHosts();
  const REAL = {
    "https://webapp-prod.cloud.remarkable.engineering": hosts.authHost,
    "https://eu.tectonic.remarkable.com": hosts.rawHost,
    "https://internal.cloud.remarkable.com": hosts.uploadHost,
  };
  globalThis.fetch = (url, init) => {
    url = String(url);
    for (const [r, t] of Object.entries(REAL)) if (url.startsWith(r)) url = t + url.slice(r.length);
    return cloud.fetch(url, init);
  };
  const box = { msgs: [], find: async () => box.msgs.filter((m) => !m.gone), label: async (id, n) => box.get(id).labels.add(n), archive: async (id) => box.get(id).labels.delete("\\Inbox"), get: (id) => box.msgs.find((m) => m.id === id) };
  let n = 0;
  const send = ({ from, to = PLUS, subject = "", files = [["a.pdf", PDF]], sent = false, auth = "" }) => {
    const parts = [auth, `From: ${from}`, `To: ${to}`, `Subject: ${subject}`, "Message-ID: <m" + ++n + "@x>", "MIME-Version: 1.0", 'Content-Type: multipart/mixed; boundary="B"', "", "--B", "Content-Type: text/plain", "", "hi"].filter(Boolean);
    for (const [name, bytes] of files) parts.push("--B", `Content-Type: application/octet-stream; name="${name}"`, `Content-Disposition: attachment; filename="${name}"`, "Content-Transfer-Encoding: base64", "", Buffer.from(bytes).toString("base64"));
    parts.push("--B--", "");
    const m = { id: "g" + n, labels: new Set(sent ? ["\\Sent", "\\Inbox"] : ["\\Inbox"]), raw: new TextEncoder().encode(parts.join("\r\n")) };
    box.msgs.push(m);
    return m;
  };
  const store = new Store(join(mkdtempSync(join(tmpdir(), "pi-")), "state.json"));
  const cfg = makeConfig({ GMAIL_USER: ME, ALLOWED_SENDERS: "mom@example.com", ...env });
  const run = () => runOnce({ mailbox: box, connectCloud: () => connect(cloud.deviceToken), store, cfg });
  const docs = () => cloud.items().filter((i) => i.kind === "document" && !i.deleted);
  const folder = (name) => cloud.items().find((i) => i.kind === "folder" && i.name === name);
  return { cloud, ids, box, send, store, cfg, run, docs, folder };
}
const pass = (d) => `Authentication-Results: mx.google.com; dkim=pass header.i=@${d}; spf=pass smtp.mailfrom=x@${d}; dmarc=pass header.from=${d}`;

test("search asks Gmail only for unfiled mail to the +paper address", () => {
  assert.equal(searchQuery(makeConfig({ GMAIL_USER: ME })), `to:${PLUS} -label:Paper-Filed -label:Paper-Refused newer_than:7d`);
});

test("your own PDF is filed into a new Inbox, labelled and archived; nothing twice", async () => {
  const w = world({ folders: [["Books"]] });
  const m = w.send({ from: `Dakota <${ME}>`, subject: "Saguaro notes", sent: true });
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().map((d) => [d.name, d.parent]), [["Saguaro notes", w.folder("Inbox").id]]);
  assert.ok(m.labels.has(FILED) && !m.labels.has("\\Inbox"));
  assert.equal(w.store.data.arrivals[0].fromName, "You");
  assert.equal(await w.run(), 0);
  assert.equal(w.docs().length, 1);
});

test("verified sender, folder hint, and refusals", async () => {
  const w = world({ folders: [["Recipes"]] });
  w.send({ from: '"Mom" <mom@example.com>', subject: "Recipes: Tamales", auth: pass("example.com") });
  const spoof = w.send({ from: "mom@example.com", subject: "x", auth: pass("evil.example") });
  const stranger = w.send({ from: "x@bad.example", subject: "x", auth: pass("bad.example") });
  const fake = w.send({ from: ME, subject: "x", files: [["bill.pdf", NOT_PDF]], sent: true });
  await w.run();
  assert.deepEqual(w.docs().map((d) => [d.name, d.parent]), [["Tamales", w.ids.Recipes]]);
  for (const m of [spoof, stranger, fake]) assert.ok(m.labels.has(REFUSED) && m.labels.has("\\Inbox"));
  const reasons = w.store.data.refused.map((r) => r.reason).join("\n");
  assert.match(reasons, /not on the list/);
  assert.match(reasons, /could not be verified/);
  assert.match(reasons, /bill\.pdf: not a PDF or EPUB/);
});

test("mail not addressed to +paper is left alone", async () => {
  const w = world();
  const m = w.send({ from: ME, to: ME, subject: "x", sent: true });
  await w.run();
  assert.equal(w.docs().length, 0);
  assert.ok(!m.labels.has(FILED) && !m.labels.has(REFUSED));
});

test("cloud outage: waits, then files once", async () => {
  const w = world();
  const m = w.send({ from: ME, subject: "Later", sent: true });
  w.cloud.setOffline(true);
  assert.equal(await w.run(), 0);
  assert.ok(!m.labels.has(FILED));
  assert.equal(Object.keys(w.store.data.progress).length, 1);
  w.cloud.setOffline(false);
  assert.equal(await w.run(), 1);
  assert.equal(w.docs().length, 1);
  assert.deepEqual(w.store.data.progress, {});
});

test("state survives a restart", async () => {
  const w = world();
  w.send({ from: ME, subject: "Kept", sent: true });
  await w.run();
  const again = new Store(w.store.path);
  assert.equal(again.data.arrivals[0].name, "Kept");
  assert.equal(again.data.seen.length, 1);
});

test("/arrivals needs the read key", async () => {
  const w = world();
  w.send({ from: ME, subject: "A", sent: true });
  await w.run();
  const server = makeServer({ store: w.store, readKey: "rk" }).listen(0, "127.0.0.1");
  await new Promise((r) => server.once("listening", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    assert.equal((await realFetch(base + "/arrivals")).status, 401);
    assert.equal((await realFetch(base + "/arrivals", { headers: { authorization: "Bearer no" } })).status, 401);
    const ok = await realFetch(base + "/arrivals", { headers: { authorization: "Bearer rk" } });
    assert.equal((await ok.json()).arrivals.length, 1);
    assert.equal((await realFetch(base + "/health")).status, 200);
  } finally {
    server.close();
  }
});

test("an item whose .content rmapi-js 14 can't validate doesn't stop filing", async () => {
  const w = world();
  const id = w.cloud.newItemId();
  const meta = { visibleName: "Inbox", type: "CollectionType", parent: "", deleted: false, lastModified: "1", version: 1, pinned: false, synced: true, modified: false, metadatamodified: false, createdTime: "1", lastOpened: "0", lastOpenedPage: 0, fileType: "", pageCount: 0, extraMetadata: {}, dummyDocument: false, textScale: 1, fontName: "" };
  w.cloud.seeding().files(id, [[`${id}.metadata`, new TextEncoder().encode(JSON.stringify(meta))], [`${id}.content`, new TextEncoder().encode("{}")]]).put();
  const odd = w.cloud.newItemId();
  const oddMeta = { ...meta, visibleName: "Odd", type: "DocumentType" };
  const oddContent = { fileType: "someday-format", pageCount: "many", pages: null, extraMetadata: [] };
  w.cloud.seeding().files(odd, [[`${odd}.metadata`, new TextEncoder().encode(JSON.stringify(oddMeta))], [`${odd}.content`, new TextEncoder().encode(JSON.stringify(oddContent))]]).put();
  w.send({ from: ME, subject: "Strict", sent: true });
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().filter((d) => d.name === "Strict").map((d) => d.parent), [id]);
});
