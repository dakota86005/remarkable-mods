// Offline tests for the Inbox relay: real MIME parsing (postal-mime), a fake
// reMarkable cloud and a fake KV. Run with `npm test`.
import { test } from "node:test";
import assert from "node:assert/strict";
import { receive, retryQueue, serve } from "../src/worker.js";
import { authPassed, cleanSubject, kindOf, splitSubject } from "../src/core.js";

// ---------------------------------------------------------------- fakes

function fakeKV() {
  const m = new Map();
  return {
    m,
    async get(k, type) {
      if (!m.has(k)) return null;
      const v = m.get(k);
      if (type === "json") return JSON.parse(v);
      if (type === "arrayBuffer") return v.buffer.slice(v.byteOffset, v.byteOffset + v.byteLength);
      return v;
    },
    async put(k, v) {
      m.set(k, v instanceof Uint8Array ? new Uint8Array(v) : v);
    },
    async delete(k) {
      m.delete(k);
    },
    async list({ prefix }) {
      return { keys: [...m.keys()].filter((k) => k.startsWith(prefix)).map((name) => ({ name })) };
    },
  };
}

function fakeCloud(folders = []) {
  const state = { folders: folders.map((f) => ({ ...f })), docs: [], failOn: new Set(), puts: 0, n: 0 };
  const adapter = {
    async folders() {
      return state.folders.map((f) => ({ ...f }));
    },
    async createFolder(name) {
      const id = "folder-" + ++state.n;
      state.folders.push({ id, name, parent: "" });
      return id;
    },
    async put(name, kind, bytes, folder) {
      state.puts++;
      if (state.failOn.has(state.puts)) throw new Error("cloud said 503");
      const id = "doc-" + ++state.n;
      state.docs.push({ id, name, kind, folder, size: bytes.length });
      return id;
    },
  };
  return { state, connect: async () => adapter };
}

const PDF = new TextEncoder().encode("%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF\n");
const EPUB = (() => {
  const head = new Uint8Array(30);
  head.set([0x50, 0x4b, 0x03, 0x04]);
  const name = new TextEncoder().encode("mimetypeapplication/epub+zip");
  const out = new Uint8Array(30 + name.length + 10);
  out.set(head);
  out.set(name, 30);
  return out;
})();
const NOT_PDF = new TextEncoder().encode("just some text pretending to be a pdf");

function b64(bytes) {
  return Buffer.from(bytes).toString("base64").replace(/.{76}/g, "$&\r\n");
}

const CF = "mx.cloudflare.net";
function passFor(domain, server = CF) {
  return `Authentication-Results: ${server};\r\n dkim=pass header.d=${domain} header.s=s1 header.b=abc;\r\n spf=pass (domain of x@${domain}) smtp.mailfrom=x@${domain};\r\n dmarc=pass header.from=${domain}`;
}

function mail({ from = "Mom <mom@example.com>", subject = "Tamales", auth, files = [["tamales.pdf", PDF]] } = {}) {
  const domain = from.match(/@([^>]+)/)[1];
  const lines = [
    auth === undefined ? passFor(domain) : auth,
    `From: ${from}`,
    "To: paper-7qk3@example.org",
    `Subject: ${subject}`,
    "MIME-Version: 1.0",
    'Content-Type: multipart/mixed; boundary="BOUND"',
    "",
    "--BOUND",
    "Content-Type: text/plain; charset=utf-8",
    "",
    "Here you go.",
  ].filter((l) => l !== null);
  for (const [name, bytes] of files) {
    lines.push(
      "--BOUND",
      `Content-Type: application/octet-stream; name="${name}"`,
      `Content-Disposition: attachment; filename="${name}"`,
      "Content-Transfer-Encoding: base64",
      "",
      b64(bytes),
    );
  }
  lines.push("--BOUND--", "");
  const raw = lines.join("\r\n");
  return { from: from.match(/<([^>]+)>/)[1], raw: new Response(raw).body };
}

function env(extra = {}) {
  return {
    INBOX: fakeKV(),
    ALLOWED_SENDERS: "mom@example.com, dakota@icloud.example",
    INBOX_FOLDER: "Inbox",
    AUTHSERV_ID: CF,
    READ_KEY: "read-key-123",
    ...extra,
  };
}

const arrivals = async (e) => (await e.INBOX.get("arrivals", "json")) || [];
const refused = async (e) => (await e.INBOX.get("refused", "json")) || [];

// ---------------------------------------------------------------- delivery

test("a PDF from an allowed, verified sender lands in a new Inbox folder", async () => {
  const e = env();
  const c = fakeCloud([{ id: "r", name: "Recipes", parent: "" }]);
  await receive(mail(), e, c.connect);
  const inbox = c.state.folders.find((f) => f.name === "Inbox");
  assert.ok(inbox, "Inbox folder made");
  assert.equal(inbox.parent, "");
  assert.deepEqual(c.state.docs.map((d) => [d.name, d.kind, d.folder]), [["Tamales", "pdf", inbox.id]]);
  const a = await arrivals(e);
  assert.equal(a.length, 1);
  assert.equal(a[0].fromName, "Mom");
  assert.equal(a[0].from, "mom@example.com");
  assert.equal(a[0].folder, "Inbox");
});

test("an existing top-level Inbox is reused; a nested one is not", async () => {
  const e = env();
  const c = fakeCloud([
    { id: "p", name: "Projects", parent: "" },
    { id: "nested", name: "Inbox", parent: "p" },
    { id: "top", name: "inbox", parent: "" },
  ]);
  await receive(mail(), e, c.connect);
  assert.equal(c.state.docs[0].folder, "top");
  assert.equal(c.state.folders.length, 3);
});

test("an EPUB is recognised by its bytes", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail({ subject: "", files: [["Dune.epub", EPUB]] }), e, c.connect);
  assert.deepEqual(c.state.docs.map((d) => [d.name, d.kind]), [["Dune", "epub"]]);
});

test("'Folder: title' files straight into an existing folder", async () => {
  const e = env();
  const c = fakeCloud([
    { id: "r", name: "Recipes", parent: "" },
    { id: "deep", name: "recipes", parent: "x" },
    { id: "x", name: "Archive", parent: "" },
  ]);
  await receive(mail({ subject: "Fwd: Re: recipes: Grandma's tamales" }), e, c.connect);
  assert.deepEqual(c.state.docs.map((d) => [d.name, d.folder]), [["Grandma's tamales", "r"]]);
});

test("a hint naming no folder keeps the whole subject and goes to the Inbox", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail({ subject: "Note: read this weekend" }), e, c.connect);
  assert.equal(c.state.docs[0].name, "Note: read this weekend");
  assert.equal(c.state.folders.find((f) => f.id === c.state.docs[0].folder).name, "Inbox");
});

test("several files keep their own names; junk attachments are skipped", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(
    mail({ subject: "Reading", files: [["a.pdf", PDF], ["logo.png", NOT_PDF], ["b.epub", EPUB]] }),
    e,
    c.connect,
  );
  assert.deepEqual(c.state.docs.map((d) => d.name), ["a", "b"]);
  assert.match((await refused(e))[0].reason, /logo\.png: not a PDF or EPUB/);
});

// ---------------------------------------------------------------- refusals

test("an unknown sender is dropped silently", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail({ from: "Spam <spam@bad.example>" }), e, c.connect);
  assert.equal(c.state.docs.length, 0);
  assert.equal((await refused(e))[0].reason, "sender is not on the list");
});

test("a forged From (DKIM for another domain) is refused", async () => {
  const e = env();
  const c = fakeCloud();
  const auth = `Authentication-Results: ${CF}; dkim=pass header.d=evil.example; spf=pass smtp.mailfrom=x@evil.example; dmarc=fail header.from=example.com`;
  await receive(mail({ auth }), e, c.connect);
  assert.equal(c.state.docs.length, 0);
  assert.match((await refused(e))[0].reason, /could not be verified/);
});

test("authentication results written by someone else's server are ignored", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail({ auth: passFor("example.com", "mx.evil.example") }), e, c.connect);
  assert.equal(c.state.docs.length, 0);
});

test("a .pdf name on a file that isn't a PDF is refused", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail({ files: [["invoice.pdf", NOT_PDF]] }), e, c.connect);
  assert.equal(c.state.docs.length, 0);
  assert.match((await refused(e))[0].reason, /invoice\.pdf: not a PDF or EPUB/);
});

test("a file over the size limit is refused", async () => {
  const e = env({ MAX_BYTES: "20" });
  const c = fakeCloud();
  await receive(mail(), e, c.connect);
  assert.equal(c.state.docs.length, 0);
  assert.match((await refused(e))[0].reason, /too large/);
});

// ---------------------------------------------------------------- retries

test("a cloud failure queues the rest, and the retry never duplicates", async () => {
  const e = env();
  const c = fakeCloud();
  c.state.failOn.add(2);
  await receive(mail({ subject: "Two", files: [["one.pdf", PDF], ["two.pdf", PDF]] }), e, c.connect);
  assert.deepEqual(c.state.docs.map((d) => d.name), ["one"]);
  assert.equal((await arrivals(e)).length, 1);
  const queued = [...e.INBOX.m.keys()].filter((k) => k.startsWith("q:"));
  assert.equal(queued.length, 2, "entry + the one undelivered file");

  await retryQueue(e, c.connect);
  assert.deepEqual(c.state.docs.map((d) => d.name), ["one", "two"]);
  assert.equal((await arrivals(e)).length, 2);
  assert.equal([...e.INBOX.m.keys()].filter((k) => k.startsWith("q:")).length, 0);
});

test("a cloud that can't even sign in queues the whole mail", async () => {
  const e = env();
  const c = fakeCloud();
  const down = async () => {
    throw new Error("auth failed");
  };
  await receive(mail(), e, down);
  assert.equal(c.state.docs.length, 0);
  await retryQueue(e, c.connect);
  assert.equal(c.state.docs.length, 1);
});

// ---------------------------------------------------------------- reading

test("/arrivals needs the read key", async () => {
  const e = env();
  const c = fakeCloud();
  await receive(mail(), e, c.connect);
  const no = await serve(new Request("https://relay/arrivals"), e);
  assert.equal(no.status, 401);
  const wrong = await serve(new Request("https://relay/arrivals", { headers: { authorization: "Bearer nope" } }), e);
  assert.equal(wrong.status, 401);
  const ok = await serve(new Request("https://relay/arrivals", { headers: { authorization: "Bearer read-key-123" } }), e);
  assert.equal(ok.status, 200);
  const body = await ok.json();
  assert.equal(body.arrivals.length, 1);
  assert.equal(body.waiting, 0);
  const later = await serve(
    new Request("https://relay/arrivals?since=" + encodeURIComponent(body.arrivals[0].at), {
      headers: { authorization: "Bearer read-key-123" },
    }),
    e,
  );
  assert.equal((await later.json()).arrivals.length, 0);
});

// ---------------------------------------------------------------- units

test("ARC results (i=1) from Cloudflare count", () => {
  const headers = [{ key: "arc-authentication-results", value: `i=1; ${CF}; dmarc=pass header.from=gmail.com` }];
  assert.equal(authPassed(headers, "me@gmail.com", CF), true);
});

test("relaxed alignment: a subdomain sender passes on the parent's DKIM", () => {
  const headers = [{ key: "authentication-results", value: `${CF}; dkim=pass header.d=example.com` }];
  assert.equal(authPassed(headers, "me@mail.example.com", CF), true);
  assert.equal(authPassed(headers, "me@notexample.com", CF), false);
});

test("subject cleaning and splitting", () => {
  assert.equal(cleanSubject("RE: Fwd: [list] Hello"), "Hello");
  assert.deepEqual(splitSubject("Recipes: Tamales"), { hint: "Recipes", title: "Tamales", whole: "Recipes: Tamales" });
  assert.equal(splitSubject("No colon here").hint, "");
});

test("kindOf looks at bytes", () => {
  assert.equal(kindOf(PDF), "pdf");
  assert.equal(kindOf(EPUB), "epub");
  assert.equal(kindOf(NOT_PDF), null);
});
