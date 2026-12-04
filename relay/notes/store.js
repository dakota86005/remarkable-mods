// The droplet's own copy of the tablet's handwriting index, plus what the cloud
// tells us about each notebook (title, folder, page order). Text only: no ink,
// no PDFs. One SQLite file, opened with Node's built-in node:sqlite.
import { DatabaseSync } from "node:sqlite";

const SCHEMA = `
CREATE TABLE IF NOT EXISTS pages (
  doc_id     TEXT NOT NULL,
  page_id    TEXT NOT NULL,
  handwritten TEXT NOT NULL DEFAULT '',
  typed      TEXT NOT NULL DEFAULT '',
  tags       TEXT NOT NULL DEFAULT '',
  first_seen TEXT NOT NULL,
  changed_at TEXT NOT NULL,
  PRIMARY KEY (doc_id, page_id)
);
CREATE TABLE IF NOT EXISTS docs (
  doc_id   TEXT PRIMARY KEY,
  title    TEXT NOT NULL DEFAULT '',
  folder   TEXT NOT NULL DEFAULT '',
  kind     TEXT NOT NULL DEFAULT '',
  modified TEXT NOT NULL DEFAULT '',
  page_order TEXT NOT NULL DEFAULT '[]',
  in_trash INTEGER NOT NULL DEFAULT 0,
  created  TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS page_fts USING fts5(
  doc_id UNINDEXED, page_id UNINDEXED, body,
  tokenize = "unicode61 remove_diacritics 2"
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
-- Printed text of PDFs and ebooks, by page (1-based), and the passages you
-- highlighted on each page. The PDF itself is never kept.
CREATE TABLE IF NOT EXISTS doc_text (
  doc_id TEXT NOT NULL, page_no INTEGER NOT NULL, text TEXT NOT NULL,
  PRIMARY KEY (doc_id, page_no)
);
CREATE TABLE IF NOT EXISTS doc_highlights (
  doc_id TEXT NOT NULL, page_id TEXT NOT NULL, text TEXT NOT NULL,
  PRIMARY KEY (doc_id, page_id)
);
CREATE TABLE IF NOT EXISTS doc_sources (
  doc_id TEXT PRIMARY KEY, pdf_hash TEXT NOT NULL DEFAULT '', rm_hash TEXT NOT NULL DEFAULT '',
  pages INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', read_at TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS text_fts USING fts5(
  doc_id UNINDEXED, page_no UNINDEXED, kind UNINDEXED, body,
  tokenize = "unicode61 remove_diacritics 2"
);
`;

export function openStore(path) {
  const db = new DatabaseSync(path);
  db.exec("PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000;");
  db.exec(SCHEMA);

  const tx = (fn) => {
    db.exec("BEGIN");
    try {
      const out = fn();
      db.exec("COMMIT");
      return out;
    } catch (err) {
      db.exec("ROLLBACK");
      throw err;
    }
  };

  const q = {
    allPages: db.prepare("SELECT doc_id, page_id, handwritten, typed, tags FROM pages"),
    insertPage: db.prepare(
      "INSERT INTO pages (doc_id, page_id, handwritten, typed, tags, first_seen, changed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ),
    updatePage: db.prepare(
      "UPDATE pages SET handwritten = ?, typed = ?, tags = ?, changed_at = ? WHERE doc_id = ? AND page_id = ?",
    ),
    deletePage: db.prepare("DELETE FROM pages WHERE doc_id = ? AND page_id = ?"),
    ftsDelete: db.prepare("DELETE FROM page_fts WHERE doc_id = ? AND page_id = ?"),
    ftsInsert: db.prepare("INSERT INTO page_fts (doc_id, page_id, body) VALUES (?, ?, ?)"),
    upsertDoc: db.prepare(`INSERT INTO docs (doc_id, title, folder, kind, modified, page_order, in_trash, created)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(doc_id) DO UPDATE SET title = excluded.title, folder = excluded.folder, kind = excluded.kind,
        modified = excluded.modified, page_order = excluded.page_order, in_trash = excluded.in_trash, created = excluded.created`),
    titleOnly: db.prepare(`INSERT INTO docs (doc_id, title) VALUES (?, ?)
      ON CONFLICT(doc_id) DO UPDATE SET title = CASE WHEN docs.title = '' THEN excluded.title ELSE docs.title END`),
    getMeta: db.prepare("SELECT v FROM meta WHERE k = ?"),
    setMeta: db.prepare("INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v"),
  };

  const body = (p) => [p.handwritten, p.typed, p.tags].filter(Boolean).join("\n");

  return {
    db,
    // `rows` is the whole index as the tablet has it now: one entry per page.
    // Pages missing from it were deleted on the tablet.
    replaceIndex(rows, now = new Date().toISOString()) {
      return tx(() => {
        const have = new Map(q.allPages.all().map((r) => [`${r.doc_id}/${r.page_id}`, r]));
        const seen = new Set();
        let added = 0, changed = 0, removed = 0;
        for (const r of rows) {
          const key = `${r.doc_id}/${r.page_id}`;
          if (seen.has(key)) continue;
          seen.add(key);
          const old = have.get(key);
          if (!old) {
            q.insertPage.run(r.doc_id, r.page_id, r.handwritten, r.typed, r.tags, now, now);
            q.ftsInsert.run(r.doc_id, r.page_id, body(r));
            added++;
          } else if (old.handwritten !== r.handwritten || old.typed !== r.typed || old.tags !== r.tags) {
            q.updatePage.run(r.handwritten, r.typed, r.tags, now, r.doc_id, r.page_id);
            q.ftsDelete.run(r.doc_id, r.page_id);
            q.ftsInsert.run(r.doc_id, r.page_id, body(r));
            changed++;
          }
          if (r.title) q.titleOnly.run(r.doc_id, r.title);
        }
        for (const key of have.keys()) {
          if (seen.has(key)) continue;
          const [doc, page] = key.split("/");
          q.deletePage.run(doc, page);
          q.ftsDelete.run(doc, page);
          removed++;
        }
        q.setMeta.run("last_ingest", now);
        return { pages: seen.size, added, changed, removed };
      });
    },

    putDocs(docs) {
      tx(() => {
        for (const d of docs) {
          q.upsertDoc.run(d.id, d.title || "", d.folder || "", d.kind || "", d.modified || "", JSON.stringify(d.pageOrder || []), d.inTrash ? 1 : 0, d.created || "");
        }
        // forget documents that are gone from the cloud altogether
        const ids = new Set(docs.map((d) => d.id));
        for (const { doc_id } of db.prepare("SELECT doc_id FROM docs").all()) {
          if (!ids.has(doc_id)) {
            db.prepare("UPDATE docs SET in_trash = 1 WHERE doc_id = ?").run(doc_id);
          }
        }
      });
    },

    source: (docId) => db.prepare("SELECT * FROM doc_sources WHERE doc_id = ?").get(docId) || null,

    // Replace a document's printed text (array of page strings) and/or its
    // highlights ({pageId: text}). Either may be undefined to leave it alone.
    putDocText(docId, { pages, highlights, pdfHash, rmHash, note = "" }, now = new Date().toISOString()) {
      tx(() => {
        const old = db.prepare("SELECT * FROM doc_sources WHERE doc_id = ?").get(docId) || {};
        if (pages) {
          db.prepare("DELETE FROM doc_text WHERE doc_id = ?").run(docId);
          db.prepare("DELETE FROM text_fts WHERE doc_id = ? AND kind = 'print'").run(docId);
          const ins = db.prepare("INSERT INTO doc_text (doc_id, page_no, text) VALUES (?, ?, ?)");
          const fts = db.prepare("INSERT INTO text_fts (doc_id, page_no, kind, body) VALUES (?, ?, 'print', ?)");
          pages.forEach((t, i) => {
            if (!t.trim()) return;
            ins.run(docId, i + 1, t);
            fts.run(docId, i + 1, t);
          });
        }
        if (highlights) {
          db.prepare("DELETE FROM doc_highlights WHERE doc_id = ?").run(docId);
          db.prepare("DELETE FROM text_fts WHERE doc_id = ? AND kind = 'highlight'").run(docId);
          const ins = db.prepare("INSERT INTO doc_highlights (doc_id, page_id, text) VALUES (?, ?, ?)");
          const fts = db.prepare("INSERT INTO text_fts (doc_id, page_no, kind, body) VALUES (?, ?, 'highlight', ?)");
          for (const [pageId, t] of Object.entries(highlights)) {
            if (!String(t).trim()) continue;
            ins.run(docId, pageId, String(t));
            fts.run(docId, pageId, String(t));
          }
        }
        db.prepare(`INSERT INTO doc_sources (doc_id, pdf_hash, rm_hash, pages, note, read_at) VALUES (?, ?, ?, ?, ?, ?)
          ON CONFLICT(doc_id) DO UPDATE SET pdf_hash = excluded.pdf_hash, rm_hash = excluded.rm_hash,
            pages = excluded.pages, note = excluded.note, read_at = excluded.read_at`).run(
          docId, pdfHash ?? old.pdf_hash ?? "", rmHash ?? old.rm_hash ?? "", pages ? pages.length : old.pages ?? 0, note, now);
      });
    },

    meta: (k) => q.getMeta.get(k)?.v ?? null,
    setMeta: (k, v) => q.setMeta.run(k, String(v)),
    close: () => db.close(),
  };
}

// Page number (1-based) of a page in its notebook, or null when we don't know
// the order yet.
export function pageNumber(pageOrderJson, pageId) {
  try {
    const i = JSON.parse(pageOrderJson || "[]").indexOf(pageId);
    return i >= 0 ? i + 1 : null;
  } catch {
    return null;
  }
}
