// End-to-end tests of the built Apps Script file against rmapi-js's
// in-memory reMarkable cloud. `npm test` builds first.
import { after, test } from "node:test";
import assert from "node:assert/strict";
import { appsScript, Cloud, Mailbox } from "./emulator.mjs";
import { authPassed, cleanSubject, kindOf, splitSubject } from "../src/core.js";

const ME = "dakota@gmail.com";
const PLUS = "dakota+paper@gmail.com";
const PDF = new TextEncoder().encode(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n",
);
const EPUB = (() => {
  const name = new TextEncoder().encode("mimetypeapplication/epub+zip");
  const out = new Uint8Array(30 + name.length + 10);
  out.set([0x50, 0x4b, 0x03, 0x04]);
  out.set(name, 30);
  return out;
})();
const NOT_PDF = new TextEncoder().encode("plain text wearing a .pdf name");
const googlePass = (d) => [["Authentication-Results", `mx.google.com; dkim=pass header.i=@${d} header.s=s1; spf=pass smtp.mailfrom=x@${d}; dmarc=pass (p=NONE) header.from=${d}`]];

const clouds = [];
after(() => Promise.all(clouds.map((c) => c.close())));

function world({ folders = [], allowed = "mom@example.com", connected = true } = {}) {
  const cloud = new Cloud();
  clouds.push(cloud);
  const ids = {};
  for (const [name, parent] of folders) ids[name] = cloud.folder(name, parent ? ids[parent] : "");
  const box = new Mailbox(ME);
  const s = appsScript({ me: ME, cloud, mailbox: box });
  if (allowed) s.props.setProperty("ALLOWED_SENDERS", allowed);
  if (connected) s.props.setProperty("RM_DEVICE_TOKEN", cloud.deviceToken());
  const docs = () => cloud.items().filter((i) => i.kind === "document");
  const folderNamed = (n) => cloud.items().find((i) => i.kind === "folder" && i.name === n);
  return { cloud, box, s, ids, docs, folderNamed };
}

// ---------------------------------------------------------------- setup

test("setup makes the labels, a 5-minute trigger and a read key, once", () => {
  const w = world({ connected: false });
  const out = w.s.ctx.setup();
  w.s.ctx.setup();
  assert.match(out, /dakota\+paper@gmail\.com/);
  assert.match(out, /set RM_CODE/);
  assert.equal(w.s.triggers.length, 1);
  assert.deepEqual(w.s.triggers[0], { fn: "checkMail", every: 5 });
  assert.ok(w.box.labels.has("Paper/Filed") && w.box.labels.has("Paper/Refused"));
  assert.match(w.s.props.getProperty("READ_KEY"), /^[0-9a-f]{32}$/);
});

test("checkMail waits politely until reMarkable is connected", async () => {
  const w = world({ connected: false });
  w.box.send({ from: `Dakota <${ME}>`, to: PLUS, subject: "x", files: [["a.pdf", PDF]], sent: true });
  assert.equal(await w.s.ctx.checkMail(), "not connected");
  assert.equal(w.docs().length, 0);
});

// ---------------------------------------------------------------- filing

test("your own PDF lands in a new Inbox folder; the mail is labelled and archived", async () => {
  const w = world({ folders: [["Recipes"]] });
  const t = w.box.send({ from: `Dakota Wise <${ME}>`, to: PLUS, subject: "Saguaro bloom notes", files: [["notes.pdf", PDF]], sent: true });
  assert.equal(await w.s.ctx.checkMail(), "1 filed");
  const inbox = w.folderNamed("Inbox");
  assert.ok(inbox);
  assert.equal(inbox.parent, "");
  assert.deepEqual(w.docs().map((d) => [d.name, d.parent]), [["Saguaro bloom notes", inbox.id]]);
  assert.ok(t.labels.has("Paper/Filed"));
  assert.equal(t.archived, true);
  const a = w.s.json("arrivals");
  assert.equal(a[0].fromName, "You");
  assert.equal(a[0].folder, "Inbox");
  // a second run finds nothing new and makes no copies
  assert.equal(await w.s.ctx.checkMail(), "nothing new");
  assert.equal(w.docs().length, 1);
});

test("an allowed sender verified by Google is filed, with their name", async () => {
  const w = world();
  w.box.send({ from: '"Mom" <mom@example.com>', to: PLUS, subject: "Tamales", files: [["t.pdf", PDF]], auth: googlePass("example.com") });
  await w.s.ctx.checkMail();
  assert.equal(w.docs().length, 1);
  assert.equal(w.s.json("arrivals")[0].fromName, "Mom");
});

test("'Folder: title' files straight into that folder; an EPUB keeps its kind", async () => {
  const w = world({ folders: [["Books"], ["Archive"], ["books", "Archive"]] });
  w.box.send({ from: ME, to: PLUS, subject: "Fwd: books: The Overstory", files: [["o.epub", EPUB]], sent: true });
  await w.s.ctx.checkMail();
  assert.deepEqual(w.docs().map((d) => [d.name, d.parent]), [["The Overstory", w.ids.Books]]);
  assert.equal(w.folderNamed("Inbox"), undefined);
});

test("several files keep their names; accents and emoji survive the trip", async () => {
  const w = world();
  w.box.send({ from: ME, to: PLUS, subject: "Reading", files: [["Café notes ☕.pdf", PDF], ["logo.png", NOT_PDF], ["Ü.epub", EPUB]], sent: true });
  await w.s.ctx.checkMail();
  assert.deepEqual(w.docs().map((d) => d.name).sort(), ["Café notes ☕", "Ü"]);
  assert.match(w.s.json("refused")[0].reason, /logo\.png: not a PDF or EPUB/);
});

test("a reply in the same thread that isn't to the address is ignored", async () => {
  const w = world();
  const t = w.box.send({ from: ME, to: PLUS, subject: "One", files: [["a.pdf", PDF]], sent: true });
  await w.s.ctx.checkMail();
  w.box.send({ thread: t, from: "mom@example.com", to: ME, subject: "Re: One", files: [["b.pdf", PDF]], auth: googlePass("example.com") });
  t.labels.clear();
  await w.s.ctx.checkMail();
  assert.equal(w.docs().length, 1);
});

// ---------------------------------------------------------------- refusals

test("strangers, spoofers and fake PDFs are refused and labelled, nothing uploaded", async () => {
  const w = world();
  const stranger = w.box.send({ from: "spam@bad.example", to: PLUS, subject: "hi", files: [["a.pdf", PDF]], auth: googlePass("bad.example") });
  const spoof = w.box.send({ from: "Mom <mom@example.com>", to: PLUS, subject: "x", files: [["a.pdf", PDF]], auth: [["Authentication-Results", "mx.evil.example; dmarc=pass header.from=example.com"]] });
  const forged = w.box.send({ from: "mom@example.com", to: PLUS, subject: "x", files: [["a.pdf", PDF]], auth: googlePass("evil.example") });
  const fake = w.box.send({ from: ME, to: PLUS, subject: "x", files: [["invoice.pdf", NOT_PDF]], sent: true });
  await w.s.ctx.checkMail();
  assert.equal(w.docs().length, 0);
  for (const t of [stranger, spoof, forged, fake]) {
    assert.ok(t.labels.has("Paper/Refused"));
    assert.equal(t.archived, false);
  }
  const reasons = w.s.json("refused").map((r) => r.reason).join("\n");
  assert.match(reasons, /not on the list/);
  assert.match(reasons, /could not be verified/);
  assert.match(reasons, /invoice\.pdf: not a PDF or EPUB/);
});

// ---------------------------------------------------------------- retries

test("when the cloud is down the mail waits, then files once when it's back", async () => {
  const w = world();
  const t = w.box.send({ from: ME, to: PLUS, subject: "Later", files: [["a.pdf", PDF]], sent: true });
  w.cloud.offline(true);
  assert.equal(await w.s.ctx.checkMail(), "0 filed");
  assert.equal(t.labels.size, 0);
  assert.equal(Object.keys(w.s.json("progress")).length, 1);
  w.cloud.offline(false);
  assert.equal(await w.s.ctx.checkMail(), "1 filed");
  assert.equal(w.docs().length, 1);
  assert.ok(t.labels.has("Paper/Filed"));
  assert.deepEqual(w.s.json("progress"), {});
});

// ---------------------------------------------------------------- reading

test("doGet serves arrivals only with the read key", async () => {
  const w = world();
  w.s.ctx.setup();
  w.box.send({ from: ME, to: PLUS, subject: "A", files: [["a.pdf", PDF]], sent: true });
  await w.s.ctx.checkMail();
  const key = w.s.props.getProperty("READ_KEY");
  assert.deepEqual(JSON.parse(w.s.ctx.doGet({ parameter: {} }).text), { error: "unauthorized" });
  assert.deepEqual(JSON.parse(w.s.ctx.doGet({ parameter: { key: "nope" } }).text), { error: "unauthorized" });
  const body = JSON.parse(w.s.ctx.doGet({ parameter: { key } }).text);
  assert.equal(body.arrivals.length, 1);
  assert.equal(body.waiting, 0);
  const since = JSON.parse(w.s.ctx.doGet({ parameter: { key, since: body.arrivals[0].at } }).text);
  assert.equal(since.arrivals.length, 0);
});

test("the arrivals list stays under the 9 KB property limit", async () => {
  const w = world();
  for (let i = 0; i < 4; i++) {
    w.box.send({ from: ME, to: PLUS, subject: "Batch " + i, files: Array.from({ length: 10 }, (_, j) => [`a long file name for the tray number ${i}-${j}.pdf`, PDF]), sent: true });
  }
  await w.s.ctx.checkMail();
  assert.equal(w.docs().length, 40);
  const a = w.s.json("arrivals");
  assert.ok(a.length > 10 && a.length < 40);
});

// ---------------------------------------------------------------- units

test("Google's own verdicts count; relaxed alignment; others' headers don't", () => {
  const h = (v) => [{ key: "authentication-results", value: v }];
  assert.equal(authPassed(h("mx.google.com; dmarc=pass header.from=gmail.com"), "me@gmail.com", "mx.google.com"), true);
  assert.equal(authPassed(h("mx.google.com; dkim=pass header.i=@example.com"), "me@mail.example.com", "mx.google.com"), true);
  assert.equal(authPassed(h("mx.google.com; dkim=pass header.i=@example.com"), "me@notexample.com", "mx.google.com"), false);
  assert.equal(authPassed(h("mx.other; dmarc=pass header.from=gmail.com"), "me@gmail.com", "mx.google.com"), false);
});

test("subjects and file kinds", () => {
  assert.equal(cleanSubject("RE: Fwd: [list] Hello"), "Hello");
  assert.deepEqual(splitSubject("Recipes: Tamales"), { hint: "Recipes", title: "Tamales", whole: "Recipes: Tamales" });
  assert.equal(kindOf(PDF), "pdf");
  assert.equal(kindOf(EPUB), "epub");
  assert.equal(kindOf(NOT_PDF), null);
});

test("connectRemarkable swaps the one-time code for a token and forgets the code", async () => {
  const w = world({ connected: false, folders: [["Books"]] });
  await assert.rejects(() => w.s.ctx.connectRemarkable(), /RM_CODE/);
  w.s.props.setProperty("RM_CODE", "abcd efgh");
  const out = await w.s.ctx.connectRemarkable();
  assert.match(out, /Connected to reMarkable \(1 folders found\)/);
  assert.equal(w.s.props.getProperty("RM_CODE"), null);
  assert.ok(w.s.props.getProperty("RM_DEVICE_TOKEN"));
  w.box.send({ from: ME, to: PLUS, subject: "After pairing", files: [["a.pdf", PDF]], sent: true });
  assert.equal(await w.s.ctx.checkMail(), "1 filed");
});

test("a big library is read in parallel batches, not one request at a time", async () => {
  const w = world();
  for (let i = 0; i < 120; i++) w.cloud.folder("Folder " + i, "");
  w.box.send({ from: ME, to: PLUS, subject: "Folder 77: Deep cut", files: [["a.pdf", PDF]], sent: true });
  await w.s.ctx.checkMail();
  assert.equal(w.docs()[0].parent, w.folderNamed("Folder 77").id);
  const st = w.s.ctx.PaperInbox.stats();
  assert.ok(st.largest >= 100, "largest batch " + st.largest);
  assert.ok(st.batches < 20, "batches " + st.batches);
});

test("a refused code says what reMarkable answered", async () => {
  const w = world({ connected: false });
  w.s.props.setProperty("RM_CODE", "abcdefgh");
  w.cloud.offline(true);
  await assert.rejects(() => w.s.ctx.connectRemarkable(), /reMarkable refused the code \([\s\S]+\)\. Codes expire/);
  w.cloud.offline(false);
});

test("checkConnection reports folders, or why the cloud refused", async () => {
  const w = world({ folders: [["Books"], ["Recipes"]] });
  assert.match(await w.s.ctx.checkConnection(), /2 folders, including Books, Recipes|2 folders, including Recipes, Books/);
  w.cloud.offline(true);
  await assert.rejects(() => w.s.ctx.checkConnection(), /reMarkable refused/);
  w.cloud.offline(false);
});

test("with Google blocked, the proxy carries every reMarkable call", async () => {
  const w = world({ connected: false, folders: [["Books"]] });
  w.cloud.blockGoogle = true;
  w.s.props.setProperty("RM_CODE", "abcdefgh");
  await assert.rejects(() => w.s.ctx.connectRemarkable(), /403/);
  w.s.props.setProperty("RM_PROXY_URL", "https://proxy.test/");
  w.s.props.setProperty("RM_PROXY_KEY", "proxy-key");
  w.s.props.setProperty("RM_CODE", "abcdefgh");
  assert.match(await w.s.ctx.connectRemarkable(), /Connected/);
  w.box.send({ from: ME, to: PLUS, subject: "Books: Via the proxy", files: [["a.pdf", PDF]], sent: true });
  assert.equal(await w.s.ctx.checkMail(), "1 filed");
  assert.equal(w.docs()[0].parent, w.ids.Books);
  assert.ok(w.cloud.viaProxy > 3);
  w.s.props.setProperty("RM_PROXY_KEY", "wrong");
  await assert.rejects(() => w.s.ctx.checkConnection(), /refused/);
});
