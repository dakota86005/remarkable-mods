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
import { connect as tcp } from "node:net";
import { authPassed, tidy } from "../src/core.js";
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

test("only Gmail's own verdict (the first one) counts; forged ones lower down do not", async () => {
  const w = world();
  const forged = pass("example.com");
  const real = "Authentication-Results: mx.google.com; dkim=none; spf=fail smtp.mailfrom=x@evil.example; dmarc=fail header.from=example.com";
  const arc = "ARC-Authentication-Results: i=1; mx.google.com; dmarc=pass header.from=example.com";
  const a = w.send({ from: "mom@example.com", subject: "a", auth: [real, forged].join("\r\n") });
  const b = w.send({ from: "mom@example.com", subject: "b", auth: [real, arc].join("\r\n") });
  const c = w.send({ from: "mom@example.com", subject: "c", auth: arc });
  const d = w.send({ from: "mom@example.com", subject: "d", auth: "Authentication-Results: mx.google.com; dmarc=pass" });
  assert.equal(await w.run(), 0);
  assert.equal(w.docs().length, 0);
  for (const m of [a, b, c, d]) assert.ok(m.labels.has(REFUSED));
  const h = (...v) => v.map((value) => ({ key: "authentication-results", value }));
  assert.equal(authPassed(h("mx.google.com; dmarc=pass header.from=example.com"), "mom@example.com", ""), false);
  assert.equal(authPassed(h("mx.google.com; dmarc=pass header.from=example.com", "mx.google.com; dmarc=fail"), "mom@example.com", "mx.google.com"), true);
});

test("strangers and oversized mail are refused without downloading the message", async () => {
  const w = world({ env: { MAX_MESSAGE_BYTES: "5000" } });
  const head = (from, to = PLUS) => new TextEncoder().encode(`From: ${from}\r\nTo: ${to}\r\n\r\n`);
  const ok = w.send({ from: ME, subject: "Mine", sent: true });
  const lazy = (m, from, size, to) => ({ id: m.id, labels: m.labels, size, head: head(from, to), full: m.raw });
  const stranger = w.send({ from: "x@bad.example" });
  const huge = w.send({ from: ME, sent: true });
  const other = w.send({ from: "x@bad.example", to: ME });
  const fetched = [];
  w.box.msgs = [lazy(ok, ME, 900), lazy(stranger, "x@bad.example", 900), lazy(huge, ME, 5001), lazy(other, "x@bad.example", 900, ME)];
  w.box.fetch = async (id) => (fetched.push(id), w.box.get(id).full);
  assert.equal(await w.run(), 1);
  assert.deepEqual(fetched, [ok.id]);
  assert.deepEqual(w.docs().map((d) => d.name), ["Mine"]);
  assert.ok(stranger.labels.has(REFUSED) && huge.labels.has(REFUSED));
  assert.ok(!other.labels.has(REFUSED) && !other.labels.has(FILED));
  assert.match(w.store.data.refused.map((r) => r.reason).join("\n"), /message too large/);
});

test("text from senders is tidied: no control characters, capped names", async () => {
  assert.equal(tidy("a\u0000b\r\nc\u2028d"), "a b c d");
  assert.equal(tidy("x".repeat(50), 10).length, 10);
  const w = world();
  w.send({ from: ME, subject: "T".repeat(500), sent: true });
  w.send({ from: `"evil\tname" <x@bad.example>`, subject: "x" });
  await w.run();
  assert.equal(w.docs()[0].name.length, 120);
  assert.ok(!/[\u0000-\u001f]/.test(JSON.stringify(w.store.data.refused).replace(/\\./g, "")));
});

test("a request with an unparsable path gets 400 and the service stays up", async () => {
  const w = world();
  const server = makeServer({ store: w.store, readKey: "rk" }).listen(0, "127.0.0.1");
  await new Promise((r) => server.once("listening", r));
  const port = server.address().port;
  try {
    const reply = await new Promise((resolve, reject) => {
      const sock = tcp(port, "127.0.0.1", () => sock.write("GET //[ HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"));
      let out = "";
      sock.on("data", (d) => (out += d));
      sock.on("end", () => resolve(out));
      sock.on("error", reject);
    });
    assert.match(reply, /^HTTP\/1\.1 400/);
    assert.equal((await realFetch(`http://127.0.0.1:${port}/health`)).status, 200);
  } finally {
    server.close();
  }
});
