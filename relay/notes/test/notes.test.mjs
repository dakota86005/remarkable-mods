// Synthetic data only: never real note text in the repo.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { execFileSync } from "node:child_process";
import { openStore, pageNumber } from "../store.js";
import { readIndex } from "../ingest.js";
import { makeTools, ftsQuery } from "../tools.js";
import { makeApp, makeSync } from "../main.js";
import { pageOrderOf, resolveFolders } from "../catalog.js";
import { splitPages, makeDocReader } from "../docs.js";

const tmp = () => mkdtempSync(join(tmpdir(), "notes-test-"));

// A database shaped like xochitl's rm-search-index.db.
function tabletIndex(rows, generation = 1796232654437241655n) {
  const dir = tmp();
  const file = join(dir, "rm-search-index.db");
  const db = new DatabaseSync(file);
  db.exec(`CREATE VIRTUAL TABLE search USING fts5(entryId, pageId, handwrittenText, authorMap UNINDEXED, wordStrokes UNINDEXED,
    digitalText, title, tags, type, tokenize="unicode61 categories 'L* M* N* Cf Co P* S*'");
    CREATE TABLE generation (id INTEGER PRIMARY KEY, value INTEGER);`);
  db.prepare("INSERT INTO generation VALUES (42, ?)").run(generation);
  const ins = db.prepare("INSERT INTO search (entryId, pageId, handwrittenText, authorMap, wordStrokes, digitalText, title, tags, type) VALUES (?,?,?,?,?,?,?,?,1)");
  for (const r of rows) ins.run(r[0], r[1], r[2], "", "1:5;3,|", r[3] || "", r[4] || "", r[5] || "");
  db.close();
  const buf = readFileSync(file);
  rmSync(dir, { recursive: true });
  return buf;
}

const NB = "11111111-1111-1111-1111-111111111111";
const PDF = "22222222-2222-2222-2222-222222222222";

function seeded() {
  const store = openStore(join(tmp(), "notes.db"));
  store.putDocs([
    { id: NB, title: "Ward notes", folder: "Work/Rotations", kind: "notebook", modified: "2026-12-01T10:00:00Z", pageOrder: ["p1", "p2", "p3"] },
    { id: PDF, title: "AAFP Depression screening update", folder: "Articles", kind: "pdf", modified: new Date().toISOString(), created: new Date().toISOString(), pageOrder: ["q1", "q2"] },
  ]);
  store.replaceIndex(
    readIndex(
      gzipSync(
        tabletIndex([
          [NB, "p1", "Potassium 3.1 → replete orally\nrecheck BMP in am", "", "Ward notes"],
          [NB, "p3", "☐ call pharmacy about vancomycin trough", "", "Ward notes", "todo"],
          [PDF, "q2", "ask Dr. Lee re: PHQ-9 cutoff", "", "AAFP Depression screening update"],
        ]),
      ),
    ).rows,
  );
  store.putDocText(PDF, { pages: ["Depression screening in adults", "Use the PHQ-9; a score of 10 or more suggests major depression."], highlights: { q2: "a score of 10 or more" }, pdfHash: "h1", rmHash: "r1" });
  return store;
}

test("reads the tablet index (plain or gzipped) and keeps the generation", () => {
  const buf = tabletIndex([[NB, "p1", "hello world"]]);
  for (const b of [buf, gzipSync(buf), Buffer.from(gzipSync(buf).toString("base64"))]) {
    const { rows, generation } = readIndex(b);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].handwritten, "hello world");
    assert.equal(generation, "1796232654437241655");
  }
  assert.throws(() => readIndex(Buffer.from("not a database at all, clearly not, no".repeat(5))), /not an SQLite/);
});

test("replaceIndex adds, changes and removes pages", () => {
  const store = openStore(join(tmp(), "n.db"));
  assert.deepEqual(store.replaceIndex([{ doc_id: "d", page_id: "a", handwritten: "one", typed: "", tags: "", title: "" }]), { pages: 1, added: 1, changed: 0, removed: 0 });
  assert.deepEqual(
    store.replaceIndex([
      { doc_id: "d", page_id: "a", handwritten: "one two", typed: "", tags: "", title: "" },
      { doc_id: "d", page_id: "b", handwritten: "three", typed: "", tags: "", title: "" },
    ]),
    { pages: 2, added: 1, changed: 1, removed: 0 },
  );
  assert.deepEqual(store.replaceIndex([{ doc_id: "d", page_id: "b", handwritten: "three", typed: "", tags: "", title: "" }]), { pages: 1, added: 0, changed: 0, removed: 1 });
  const t = makeTools(store);
  assert.match(t.search({ query: "two" }), /Nothing/);
  assert.match(t.search({ query: "three" }), /three/);
});

test("search finds handwriting, printed text, highlights and titles", () => {
  const t = makeTools(seeded());
  const a = t.search({ query: "potassium" });
  assert.match(a, /Work\/Rotations\/Ward notes, page 1 \(your writing/);
  const b = t.search({ query: "PHQ-9" });
  assert.match(b, /printed text/);
  assert.match(b, /your writing/);
  assert.match(t.search({ query: "score of 10" }), /your highlight/);
  assert.match(t.search({ query: "AAFP depression" }), /Titles that match:\n• Articles\/AAFP Depression screening update/);
  assert.match(t.search({ query: "vancomyc" }), /page 3/); // prefix search
  assert.match(t.search({ query: "potassium zebra" }), /some of them/);
});

test("ftsQuery is safe with quotes and operators", () => {
  assert.equal(ftsQuery('a "b" OR c*'), '"a" "b" "OR" "c"');
  assert.equal(ftsQuery("   "), null);
  const t = makeTools(seeded());
  assert.doesNotThrow(() => t.search({ query: 'NEAR( "x" ) AND -' }));
});

test("read_document interleaves printed text, highlights and handwriting", () => {
  const t = makeTools(seeded());
  const r = t.readDocument({ document: "aafp" });
  assert.match(r, /# Articles\/AAFP Depression screening update/);
  assert.match(r, /## Page 2\nUse the PHQ-9.*\n\n\[You highlighted\]\na score of 10 or more\n\n\[Your handwriting on this page\]\nask Dr\. Lee/s);
  assert.match(t.readDocument({ document: "Ward notes", from_page: 3 }), /## Page 3\n\[Your handwriting\]\n☐ call pharmacy/);
  assert.match(t.readDocument({ document: "nothing like this" }), /No document is called/);
});

test("list_documents filters by kind, title and recency", () => {
  const t = makeTools(seeded());
  const r = t.listDocuments({ kind: "pdf", changed_within_days: 31 });
  assert.match(r, /AAFP/);
  assert.doesNotMatch(r, /Ward notes/);
  assert.match(t.listDocuments({ title: "ward" }), /2 handwritten pages/);
});

test("trash and recent", () => {
  const store = seeded();
  const t = makeTools(store);
  assert.match(t.recent({ days: 1 }), /Ward notes, page 1/);
  store.putDocs([{ id: PDF, title: "AAFP Depression screening update", folder: "Articles", kind: "pdf", pageOrder: [], inTrash: true }]);
  assert.doesNotMatch(t.search({ query: "PHQ" }), /AAFP/);
  assert.match(t.status(), /handwritten pages/);
});

test("page order from both .content shapes, folders and trash", () => {
  assert.deepEqual(pageOrderOf({ pages: ["a", "b"] }), ["a", "b"]);
  assert.deepEqual(
    pageOrderOf({ cPages: { pages: [{ id: "b", idx: { value: "bb" } }, { id: "x", idx: { value: "ab" }, deleted: { value: 1 } }, { id: "a", idx: { value: "ba" } }] } }),
    ["a", "b"],
  );
  const r = resolveFolders([
    { id: "f1", type: "CollectionType", name: "Work", parent: "" },
    { id: "f2", type: "CollectionType", name: "Rotations", parent: "f1" },
    { id: "d1", type: "DocumentType", name: "N", parent: "f2" },
    { id: "f3", type: "CollectionType", name: "Old", parent: "trash" },
    { id: "d2", type: "DocumentType", name: "M", parent: "f3" },
  ]);
  assert.equal(r[2].folder, "Work/Rotations");
  assert.equal(r[2].trash, false);
  assert.equal(r[4].trash, true);
  assert.equal(pageNumber('["a","b"]', "b"), 2);
});

test("PDF text is split by page; highlights are read from .rm v6", async () => {
  assert.deepEqual(splitPages("one\n\fTwo  \n\n\n\nthree\f"), ["one", "Two\n\nthree"]);
  // a real PDF, made with typst-free means: pdftotext must be on PATH
  let havePdftotext = true;
  try {
    execFileSync("pdftotext", ["-v"], { stdio: "ignore" });
  } catch {
    havePdftotext = false;
  }
  const pdf = Buffer.from(
    "%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>endobj " +
      "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F1 7 0 R>>>>>>endobj " +
      "4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Page one text) Tj ET\nendstream endobj " +
      "5 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 6 0 R/Resources<</Font<</F1 7 0 R>>>>>>endobj " +
      "6 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Page two text) Tj ET\nendstream endobj " +
      "7 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF",
  );
  const store = openStore(join(tmp(), "d.db"));
  const api = {
    raw: {
      getEntries: async () => ({ entries: [{ id: `${PDF}.pdf`, hash: "p1" }] }),
      getHash: async () => pdf,
    },
  };
  const reader = makeDocReader({ api, store });
  if (havePdftotext) {
    assert.equal(await reader.refresh({ id: PDF, hash: "x" }), "updated");
    assert.deepEqual(store.db.prepare("SELECT page_no, text FROM doc_text ORDER BY page_no").all().map((r) => [r.page_no, r.text]), [[1, "Page one text"], [2, "Page two text"]]);
    assert.equal(await reader.refresh({ id: PDF, hash: "x" }), "same");
  }
  // highlights: a synthetic .rm v6 page holding one highlighted passage (needs rmscene)
  let haveRmscene = true;
  try {
    execFileSync("python3", ["-c", "import rmscene"], { stdio: "ignore" });
  } catch {
    haveRmscene = false;
  }
  if (haveRmscene) {
    const rm = readFileSync(new URL("./fixtures/highlight.rm", import.meta.url));
    const api2 = { raw: { getEntries: async () => ({ entries: [{ id: `${PDF}/q2.rm`, hash: "r9" }] }), getHash: async () => rm } };
    const s2 = openStore(join(tmp(), "h.db"));
    assert.equal(await makeDocReader({ api: api2, store: s2 }).refresh({ id: PDF, hash: "y" }), "updated");
    assert.deepEqual(s2.db.prepare("SELECT page_id, text FROM doc_highlights").all().map((r) => [r.page_id, r.text]), [["q2", "score of 10"]]);
  }
});

test("HTTP: ingest needs the key; MCP lists and calls tools; secret path required", async () => {
  const store = seeded();
  let ingested = 0;
  const app = makeApp({ store, ingestKey: "k".repeat(32), mcpSecret: "s".repeat(32), onIngest: () => ingested++, log: () => {} });
  await new Promise((r) => app.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${app.address().port}`;
  try {
    const body = gzipSync(tabletIndex([[NB, "p1", "magnesium 1.6"]]));
    assert.equal((await fetch(`${base}/notes/ingest`, { method: "POST", body })).status, 401);
    const ok = await fetch(`${base}/notes/ingest`, { method: "POST", body, headers: { authorization: `Bearer ${"k".repeat(32)}` } });
    assert.equal(ok.status, 200);
    assert.equal((await ok.json()).pages, 1);
    assert.equal(ingested, 1);
    const bad = await fetch(`${base}/notes/ingest`, { method: "POST", body: "nope", headers: { authorization: `Bearer ${"k".repeat(32)}` } });
    assert.equal(bad.status, 400);

    assert.equal((await fetch(`${base}/notes/mcp/wrong`, { method: "POST", body: "{}" })).status, 404);
    const rpc = async (method, params, id = 1) => {
      const r = await fetch(`${base}/notes/mcp/${"s".repeat(32)}`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        body: JSON.stringify({ jsonrpc: "2.0", id, method, params }),
      });
      assert.equal(r.status, 200, await r.clone().text());
      return r.json();
    };
    const init = await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "1" } });
    assert.equal(init.result.serverInfo.name, "paper-notes");
    const list = await rpc("tools/list", {});
    assert.deepEqual(list.result.tools.map((t) => t.name).sort(), ["index_status", "list_documents", "read_document", "recent_notes", "search_notes"]);
    assert.ok(list.result.tools.every((t) => t.annotations.readOnlyHint));
    const call = await rpc("tools/call", { name: "search_notes", arguments: { query: "magnesium" } });
    assert.match(call.result.content[0].text, /Ward notes, page 1/);
  } finally {
    app.close();
  }
});

test("sync reads the catalog, then only changed PDFs", async () => {
  const store = openStore(join(tmp(), "s.db"));
  const refreshed = [];
  const docs = [
    { id: PDF, title: "A", folder: "", kind: "pdf", pageOrder: [], ref: { id: PDF, hash: "h1" } },
    { id: NB, title: "B", folder: "", kind: "notebook", pageOrder: [], ref: { id: NB, hash: "h2" } },
  ];
  const sync = makeSync({
    store,
    connect: async () => ({ api: {}, catalog: async () => docs }),
    makeReader: () => ({ refresh: async (ref) => (refreshed.push(ref.id), "updated") }),
    log: () => {},
  });
  await sync();
  await sync();
  assert.deepEqual(refreshed, [PDF]);
  docs[0].ref = { id: PDF, hash: "h3" };
  await sync();
  assert.deepEqual(refreshed, [PDF, PDF]);
  assert.ok(store.meta("last_catalog"));
});

test("ask: runs Claude with the read-only tools and reports what it read", async () => {
  const { makeAsk, MODEL } = await import("../ask.js");
  const tools = makeTools(seeded());
  let seen;
  const client = {
    beta: {
      messages: {
        toolRunner: (params) => {
          seen = params;
          return (async () => {
            const byName = Object.fromEntries(params.tools.map((t) => [t.name, t]));
            const hit = await byName.search_notes.run({ query: "PHQ-9" });
            assert.match(hit, /AAFP/);
            await byName.read_document.run({ document: "AAFP", from_page: 2 });
            return { stop_reason: "end_turn", content: [{ type: "text", text: "A score of 10 or more [AAFP p. 2]." }], usage: {} };
          })();
        },
      },
    },
  };
  const ask = makeAsk({ tools, client });
  const r = await ask({ question: "what PHQ-9 cutoff did the AAFP piece use?" });
  assert.equal(r.answer, "A score of 10 or more [AAFP p. 2].");
  assert.deepEqual(r.sources, [{ document: "Articles/AAFP Depression screening update", from: 2, to: null }]);
  assert.equal(seen.model, MODEL);
  assert.deepEqual(seen.tools.map((t) => t.name).sort(), ["list_documents", "read_document", "recent_notes", "search_notes"]);
  assert.equal(seen.fallbacks, "default");
  assert.equal((await ask({ question: "  " })).sources.length, 0);
});

test("HTTP: /ask needs the tablet key and a configured key", async () => {
  const store = seeded();
  const k = "k".repeat(32);
  const mk = (ask) => makeApp({ store, ingestKey: k, mcpSecret: "s".repeat(32), ask, log: () => {} });
  for (const [ask, want] of [[null, 503], [async ({ question }) => ({ answer: `you asked ${question}`, sources: [] }), 200]]) {
    const app = mk(ask);
    await new Promise((r) => app.listen(0, "127.0.0.1", r));
    const base = `http://127.0.0.1:${app.address().port}/notes/ask`;
    try {
      assert.equal((await fetch(base, { method: "POST", body: "{}" })).status, 401);
      const r = await fetch(base, { method: "POST", body: JSON.stringify({ question: "hi" }), headers: { authorization: `Bearer ${k}` } });
      assert.equal(r.status, want);
      if (want === 200) assert.equal((await r.json()).answer, "you asked hi");
    } finally {
      app.close();
    }
  }
});
