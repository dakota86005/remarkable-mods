// Server edition: real MIME (postal-mime), the real rmapi-js 14 client talking
// to rmapi-js 15's in-memory reMarkable cloud through fetch, a fake Gmail.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { request } from "node:http";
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
  const hooks = { failFetch: () => false };
  globalThis.fetch = async (url, init) => {
    url = String(url);
    if (hooks.failFetch(url, init)) throw new TypeError("fetch failed");
    for (const [r, t] of Object.entries(REAL)) if (url.startsWith(r)) url = t + url.slice(r.length);
    return cloud.fetch(url, init);
  };
  const box = { msgs: [], find: async () => box.msgs.filter((m) => !m.gone), label: async (id, n) => box.get(id).labels.add(n), archive: async (id) => box.get(id).labels.delete("\\Inbox"), get: (id) => box.msgs.find((m) => m.id === id) };
  let n = 0;
  const send = ({ from, to = PLUS, subject = "", files = [["a.pdf", PDF]], sent = false, auth = "", extra = [] }) => {
    const parts = [auth, `From: ${from}`, `To: ${to}`, `Subject: ${subject}`, "Message-ID: <m" + ++n + "@x>", "MIME-Version: 1.0", 'Content-Type: multipart/mixed; boundary="B"', "", "--B", "Content-Type: text/plain", "", "hi"].filter(Boolean);
    for (const e of extra) parts.push("--B", ...e);
    for (const [name, bytes] of files) parts.push("--B", `Content-Type: application/octet-stream; name="${name}"`, `Content-Disposition: attachment; filename="${name}"`, "Content-Transfer-Encoding: base64", "", Buffer.from(bytes).toString("base64"));
    parts.push("--B--", "");
    const m = { id: "g" + n, labels: new Set(sent ? ["\\Sent", "\\Inbox"] : ["\\Inbox"]), raw: new TextEncoder().encode(parts.join("\r\n")) };
    box.msgs.push(m);
    return m;
  };
  const store = new Store(join(mkdtempSync(join(tmpdir(), "pi-")), "state.json"));
  const cfg = makeConfig({ GMAIL_USER: ME, ALLOWED_SENDERS: "mom@example.com", ...env });
  const log = [];
  const run = (opts = {}) => runOnce({ mailbox: box, connectCloud: () => connect(cloud.deviceToken), store, cfg, log: (s) => log.push(s), ...opts });
  const docs = () => cloud.items().filter((i) => i.kind === "document" && !i.deleted);
  const folder = (name) => cloud.items().find((i) => i.kind === "folder" && i.name === name);
  return { cloud, ids, box, send, store, cfg, run, docs, folder, hooks, log };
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

test("Gmail failing to take the label never files twice; the label is retried", async () => {
  const w = world();
  const m = w.send({ from: ME, subject: "Once", sent: true });
  const label = w.box.label;
  w.box.label = async () => {
    throw new Error("connection closed");
  };
  assert.equal(await w.run(), 1);
  assert.ok(!m.labels.has(FILED));
  assert.deepEqual(w.store.data.progress, {}, "nothing left waiting");
  w.box.label = label;
  assert.equal(await w.run(), 0);
  assert.ok(m.labels.has(FILED) && !m.labels.has("\\Inbox"));
  assert.deepEqual(w.store.data.unlabelled, {});
  assert.equal(w.docs().length, 1);
});

test("each upload is recorded as it happens, so a later failure or crash never repeats it", async () => {
  const w = world();
  w.send({ from: ME, subject: "Two", sent: true, files: [["one.pdf", PDF], ["two.pdf", PDF]] });
  let puts = 0;
  const flaky = async () => {
    const c = await connect(w.cloud.deviceToken);
    const put = c.put;
    c.put = async (...a) => {
      if (++puts === 2) throw new Error("cloud hiccup");
      return put(...a);
    };
    return c;
  };
  assert.equal(await w.run({ connectCloud: flaky }), 0);
  const disk = new Store(w.store.path); // what a restart would see
  assert.equal(Object.values(disk.data.progress)[0].done, 1);
  assert.deepEqual(disk.data.arrivals.map((a) => a.name), ["one"]);
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().map((d) => d.name).sort(), ["one", "two"]);
});

test("a retry doesn't note the same skipped attachment again", async () => {
  const w = world();
  w.send({ from: ME, subject: "Mixed", sent: true, files: [["a.pdf", PDF], ["notes.txt", NOT_PDF]] });
  w.cloud.setOffline(true);
  await w.run();
  await w.run();
  w.cloud.setOffline(false);
  assert.equal(await w.run(), 1);
  assert.equal(w.store.data.refused.filter((r) => /notes\.txt/.test(r.reason)).length, 1);
});

test("a PDF inside mail forwarded as an attachment is filed", async () => {
  const w = world();
  const inner = ["From: x@y.example", "Subject: inner", "MIME-Version: 1.0", 'Content-Type: multipart/mixed; boundary="I"', "", "--I", "Content-Type: text/plain", "", "hi", "--I", 'Content-Type: application/pdf; name="in.pdf"', 'Content-Disposition: attachment; filename="in.pdf"', "Content-Transfer-Encoding: base64", "", Buffer.from(PDF).toString("base64"), "--I--", ""].join("\r\n");
  w.send({ from: ME, subject: "Fwd: inner", sent: true, files: [], extra: [["Content-Type: message/rfc822", 'Content-Disposition: attachment; filename="fwd.eml"', "", inner]] });
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().map((d) => d.name), ["inner"]);
});

test("the +paper address matches whatever case or Gmail dots it was written with", async () => {
  const w = world({ env: { ALIAS: "Paper" } });
  assert.equal(w.cfg.address, PLUS);
  w.send({ from: ME, to: "Da.Kota+PAPER@googlemail.com", subject: "Dots", sent: true });
  assert.equal(await w.run(), 1);
});

test("a mailbox that fetches sources lazily is only asked for unseen mail", async () => {
  const w = world();
  w.send({ from: ME, to: ME, subject: "not for paper", sent: true });
  w.send({ from: ME, subject: "Lazy", sent: true });
  const fetched = [];
  const box = { ...w.box, label: w.box.label, archive: w.box.archive };
  box.find = async (q, skip) => w.box.msgs.filter((m) => !skip(m.id)).map(({ id, labels }) => ({ id, labels }));
  box.fetch = async (id) => (fetched.push(id), w.box.get(id).raw);
  assert.equal(await w.run({ mailbox: box }), 1);
  assert.equal(await w.run({ mailbox: box }), 0);
  assert.deepEqual(fetched, ["g1", "g2"].map((id) => w.box.msgs.find((m) => m.id === id).id));
});

test("a failed metadata read doesn't make a second Inbox", async () => {
  const w = world();
  for (let i = 0; i < 40; i++) w.cloud.newItemId(); // a folder no earlier test has cached
  const inbox = w.cloud.newItemId();
  w.cloud.seeding().folder(inbox, "Inbox", "").put();
  w.send({ from: ME, subject: "Careful", sent: true });
  w.hooks.failFetch = (url, init) => String((init && init.headers && init.headers["rm-filename"]) || "") === `${inbox}.metadata`;
  const awake = setInterval(() => {}, 1000); // rmapi-js's retry backoff doesn't hold the event loop open
  try {
    assert.equal(await w.run(), 0);
  } finally {
    clearInterval(awake);
  }
  assert.equal(w.cloud.items().filter((i) => i.kind === "folder" && i.name === "Inbox").length, 1);
  w.hooks.failFetch = () => false;
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().map((d) => d.parent), [inbox]);
});

test("a folder inside a trashed folder isn't a target", async () => {
  const w = world();
  const old = w.cloud.newItemId();
  w.cloud.seeding().folder(old, "Old", "trash").put();
  const inner = w.cloud.newItemId();
  w.cloud.seeding().folder(inner, "Recipes", old).put();
  w.send({ from: ME, subject: "Recipes: Soup", sent: true });
  assert.equal(await w.run(), 1);
  assert.deepEqual(w.docs().map((d) => [d.name, d.parent]), [["Recipes: Soup", w.folder("Inbox").id]]);
});

test("a damaged state file is kept aside, not silently overwritten", () => {
  const dir = mkdtempSync(join(tmpdir(), "pi-"));
  const path = join(dir, "state.json");
  writeFileSync(path, '{"seen": ["a"');
  const notes = [];
  const s = new Store(path, { log: (m) => notes.push(m) });
  assert.deepEqual(s.data.seen, []);
  assert.match(notes[0], /unreadable/);
  assert.ok(readdirSync(dir).some((f) => f.startsWith("state.json.corrupt-")));
});

test("/arrivals: a malformed request is refused without taking the server down; since uses when it was filed", async () => {
  const w = world();
  w.store.data.arrivals = [{ name: "late", at: "2026-01-01T00:00:00.000Z", filedAt: "2026-01-05T00:00:00.000Z" }];
  const server = makeServer({ store: w.store, readKey: "rk" }).listen(0, "127.0.0.1");
  await new Promise((r) => server.once("listening", r));
  const port = server.address().port;
  try {
    const status = await new Promise((resolve, reject) => {
      const req = request({ host: "127.0.0.1", port, path: "//[", method: "GET" }, (res) => (res.resume(), resolve(res.statusCode)));
      req.on("error", reject);
      req.end();
    });
    assert.equal(status, 400);
    const res = await realFetch(`http://127.0.0.1:${port}/arrivals?since=2026-01-02T00:00:00.000Z`, { headers: { authorization: "Bearer rk" } });
    assert.deepEqual((await res.json()).arrivals.map((a) => a.name), ["late"]);
  } finally {
    server.close();
  }
});

test("lazy mailbox: unseen mail is screened by its address lines before any download, and oversized mail not for +paper isn't noted", async () => {
  const w = world({ env: { MAX_MESSAGE_BYTES: "5000" } });
  const ok = w.send({ from: ME, subject: "Mine", sent: true });
  const stranger = w.send({ from: "x@bad.example" });
  const bigOther = w.send({ from: ME, to: ME, sent: true });
  const sizes = { [bigOther.id]: 9000 };
  const head = (m) => m.raw.slice(0, new TextDecoder().decode(m.raw).indexOf("\r\n\r\n") + 4);
  const fetched = [];
  const box = { ...w.box, label: w.box.label, archive: w.box.archive };
  box.find = async (q, skip) => w.box.msgs.filter((m) => !skip(m.id)).map((m) => ({ id: m.id, labels: m.labels, size: sizes[m.id] || 900, head: head(m) }));
  box.fetch = async (id) => (fetched.push(id), w.box.get(id).raw);
  assert.equal(await w.run({ mailbox: box }), 1);
  assert.equal(await w.run({ mailbox: box }), 0);
  assert.deepEqual(fetched, [ok.id]);
  assert.ok(stranger.labels.has(REFUSED));
  assert.ok(!bigOther.labels.has(REFUSED));
  assert.equal(w.store.data.refused.length, 1);
});

test("#study in the subject rebuilds the PDFs first and leaves the tag out of the name", async () => {
  const w = world({ folders: [["Cardiology"]] });
  w.send({ from: `Dakota <${ME}>`, subject: "Cardiology: Heart failure review #study", sent: true });
  w.send({ from: `Dakota <${ME}>`, subject: "Plain one", sent: true });
  const seen = [];
  const study = async (files) => { seen.push(files.map((f) => f.filename)); return files; };
  assert.equal(await w.run({ study }), 2);
  assert.deepEqual(seen, [["a.pdf"]], "only the tagged mail is rebuilt");
  const names = w.docs().map((d) => [d.name, d.parent]).sort();
  assert.deepEqual(names, [["Heart failure review", w.folder("Cardiology").id], ["Plain one", w.folder("Inbox").id]]);
});
