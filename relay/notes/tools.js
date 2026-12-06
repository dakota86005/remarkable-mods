// What Claude can ask. All read-only, all over the droplet's text copy:
// your handwriting (from the tablet's own index), the printed text of PDFs and
// ebooks, and what you highlighted in them.
import { pageNumber } from "./store.js";

// Turn what a person (or Claude) typed into a safe FTS5 query: every word must
// appear, and the last word may be a prefix ("hypokal" finds "hypokalemia").
export function ftsQuery(text, { any = false } = {}) {
  const words = String(text || "")
    .normalize("NFKC")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean)
    .slice(0, 12);
  if (!words.length) return null;
  const quoted = words.map((w, i) => `"${w}"${i === words.length - 1 && w.length >= 3 ? "*" : ""}`);
  return quoted.join(any ? " OR " : " ");
}

const where = (d) => (d.folder ? `${d.folder}/` : "") + (d.title || "(untitled)");
const day = (s) => (s ? String(s).slice(0, 10) : "unknown");
const MAX_READ = 60000; // characters per read_document answer

export function makeTools(store) {
  const db = store.db;
  const docRow = db.prepare("SELECT * FROM docs WHERE doc_id = ?");

  function hits(q, limit) {
    const notes = db
      .prepare(
        `SELECT f.doc_id, f.page_id, snippet(page_fts, 2, '«', '»', ' … ', 24) AS snip, bm25(page_fts) AS score,
                p.changed_at, d.title, d.folder, d.page_order
         FROM page_fts f JOIN pages p ON p.doc_id = f.doc_id AND p.page_id = f.page_id
         LEFT JOIN docs d ON d.doc_id = f.doc_id
         WHERE page_fts MATCH ? AND COALESCE(d.in_trash, 0) = 0 ORDER BY score LIMIT ?`,
      )
      .all(q, limit)
      .map((r) => ({ ...r, kind: "your writing", page: pageNumber(r.page_order, r.page_id) }));
    const text = db
      .prepare(
        `SELECT f.doc_id, f.page_no, f.kind, snippet(text_fts, 3, '«', '»', ' … ', 24) AS snip, bm25(text_fts) AS score,
                d.title, d.folder, d.page_order, d.modified AS changed_at
         FROM text_fts f JOIN docs d ON d.doc_id = f.doc_id
         WHERE text_fts MATCH ? AND d.in_trash = 0 ORDER BY score LIMIT ?`,
      )
      .all(q, limit)
      .map((r) => ({
        ...r,
        kind: r.kind === "highlight" ? "your highlight" : "printed text",
        page: r.kind === "highlight" ? pageNumber(r.page_order, String(r.page_no)) : Number(r.page_no),
      }));
    return { rows: [...notes, ...text].sort((a, b) => a.score - b.score).slice(0, limit) };
  }

  function search({ query, limit = 20 }) {
    limit = Math.max(1, Math.min(50, limit | 0 || 20));
    const all = ftsQuery(query);
    if (!all) return "Give me at least one word to look for.";
    let { rows } = hits(all, limit);
    const words = String(query).toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 1);
    const titles = db
      .prepare("SELECT doc_id, title, folder, modified AS changed_at, kind AS dkind FROM docs WHERE in_trash = 0 AND title <> '' ORDER BY modified DESC")
      .all()
      .filter((d) => {
        const t = `${d.folder}/${d.title}`.toLowerCase();
        return words.length && words.filter((w) => t.includes(w)).length >= Math.min(2, words.length);
      })
      .slice(0, 10);
    let note = "";
    if (!rows.length) {
      const any = ftsQuery(query, { any: true });
      if (any !== all) ({ rows } = hits(any, limit));
      if (rows.length) note = "(No page has all of those words; these have some of them.)\n\n";
    }
    const parts = [];
    if (titles.length) parts.push("Titles that match:\n" + titles.map((t) => `• ${where(t)} (${t.dkind || "notebook"}, changed ${day(t.changed_at)}) [${t.doc_id}]`).join("\n"));
    if (rows.length)
      parts.push(
        note +
          rows
            .map((r) => `• ${where(r)}, page ${r.page ?? "?"} (${r.kind}, changed ${day(r.changed_at)})\n  ${String(r.snip).replace(/\s+/g, " ")}\n  [${r.doc_id}]`)
            .join("\n"),
      );
    return parts.length ? parts.join("\n\n") : `Nothing in your notebooks, PDFs or highlights matches "${query}".`;
  }

  function listDocuments({ title, folder, changed_within_days, kind }) {
    const t = String(title || "").trim();
    const f = String(folder || "").trim();
    const since = changed_within_days ? new Date(Date.now() - Number(changed_within_days) * 864e5).toISOString() : "";
    const k = String(kind || "").toLowerCase();
    const rows = db
      .prepare(
        `SELECT d.*, (SELECT COUNT(*) FROM pages p WHERE p.doc_id = d.doc_id) AS written,
                (SELECT COUNT(*) FROM doc_text x WHERE x.doc_id = d.doc_id) AS printed,
                (SELECT COUNT(*) FROM doc_highlights h WHERE h.doc_id = d.doc_id) AS highlighted
         FROM docs d WHERE d.in_trash = 0
           AND (? = '' OR lower(d.title) LIKE '%' || lower(?) || '%')
           AND (? = '' OR lower(d.folder) LIKE '%' || lower(?) || '%')
           AND (? = '' OR d.modified >= ? OR d.created >= ?)
           AND (? = '' OR (? = 'notebook' AND d.kind NOT IN ('pdf','epub')) OR d.kind = ?)
         ORDER BY d.modified DESC LIMIT 200`,
      )
      .all(t, t, f, f, since, since, since, k, k, k);
    if (!rows.length) return "No documents match.";
    return rows
      .map((r) => {
        const bits = [];
        if (r.written) bits.push(`${r.written} handwritten page${r.written === 1 ? "" : "s"}`);
        if (r.printed) bits.push(`${r.printed} pages of text`);
        if (r.highlighted) bits.push(`highlights on ${r.highlighted} page${r.highlighted === 1 ? "" : "s"}`);
        return `• ${where(r)} (${r.kind || "notebook"}; added ${day(r.created)}, changed ${day(r.modified)}${bits.length ? "; " + bits.join(", ") : ""}) [${r.doc_id}]`;
      })
      .join("\n");
  }

  function findDoc(name) {
    const s = String(name || "").trim();
    if (!s) return { error: "Name a document (title or id)." };
    const exact = docRow.get(s);
    if (exact) return { doc: exact };
    const rows = db
      .prepare(
        `SELECT * FROM docs WHERE in_trash = 0 AND lower(title) LIKE '%' || lower(?) || '%'
         ORDER BY (lower(title) = lower(?)) DESC, modified DESC LIMIT 6`,
      )
      .all(s, s);
    if (!rows.length) return { error: `No document is called "${s}". Try list_documents or search_notes.` };
    if (rows.length > 1 && rows[0].title.toLowerCase() !== s.toLowerCase())
      return { error: `Several documents match "${s}":\n${rows.map((r) => `• ${where(r)} [${r.doc_id}]`).join("\n")}\nAsk again with one of those ids.` };
    return { doc: rows[0] };
  }

  function readDocument({ document, from_page, to_page }) {
    const { doc, error } = findDoc(document);
    if (error) return error;
    const order = JSON.parse(doc.page_order || "[]");
    const written = new Map(db.prepare("SELECT * FROM pages WHERE doc_id = ?").all(doc.doc_id).map((p) => [p.page_id, p]));
    const printed = new Map(db.prepare("SELECT page_no, text FROM doc_text WHERE doc_id = ?").all(doc.doc_id).map((p) => [p.page_no, p.text]));
    const marked = new Map(db.prepare("SELECT page_id, text FROM doc_highlights WHERE doc_id = ?").all(doc.doc_id).map((p) => [p.page_id, p.text]));
    // Pages in tablet order; for a PDF, page n of the order is page n of the
    // file unless you inserted blank pages (reMarkable keeps no other mapping
    // that we read).
    const ids = order.length ? order : [...written.keys()];
    const total = Math.max(ids.length, printed.size ? Math.max(...printed.keys()) : 0);
    const lo = Math.max(1, Number(from_page) || 1);
    const hi = Math.min(total || 1, Number(to_page) || total || 1);
    const out = [];
    let size = 0;
    let stoppedAt = null;
    for (let n = lo; n <= hi; n++) {
      const id = ids[n - 1];
      const bits = [];
      if (printed.has(n)) bits.push(printed.get(n));
      if (id && marked.has(id)) bits.push(`[You highlighted]\n${marked.get(id)}`);
      const w = id && written.get(id);
      if (w && (w.handwritten || w.typed)) bits.push(`[Your handwriting${doc.kind === "pdf" || doc.kind === "epub" ? " on this page" : ""}]\n${[w.handwritten, w.typed].filter(Boolean).join("\n")}`);
      if (!bits.length) continue;
      const block = `## Page ${n}\n${bits.join("\n\n")}`;
      if (size + block.length > MAX_READ && out.length) {
        stoppedAt = n;
        break;
      }
      out.push(block);
      size += block.length;
    }
    const src = store.source(doc.doc_id);
    const head = `# ${where(doc)}\n${doc.kind || "notebook"}, ${total} pages; added ${day(doc.created)}, changed ${day(doc.modified)}.${src && src.note ? ` (${src.note})` : ""}`;
    const tail = stoppedAt ? `\n\n(Stopped at page ${stoppedAt - 1} to keep this short; ask again with from_page ${stoppedAt}.)` : "";
    return out.length ? `${head}\n\n${out.join("\n\n")}${tail}` : `${head}\n\nNo text on those pages yet.`;
  }

  function recent({ days = 7, limit = 40 }) {
    days = Math.max(1, Math.min(365, Number(days) || 7));
    limit = Math.max(1, Math.min(100, limit | 0 || 40));
    const since = new Date(Date.now() - days * 864e5).toISOString();
    const rows = db
      .prepare(
        `SELECT p.*, d.title, d.folder, d.page_order FROM pages p LEFT JOIN docs d ON d.doc_id = p.doc_id
         WHERE p.changed_at >= ? AND COALESCE(d.in_trash, 0) = 0 ORDER BY p.changed_at DESC LIMIT ?`,
      )
      .all(since, limit);
    if (!rows.length) return `No handwriting new or changed in the last ${days} days.`;
    return rows
      .map((r) => `## ${where(r)}, page ${pageNumber(r.page_order, r.page_id) ?? "?"} (${r.changed_at.slice(0, 16).replace("T", " ")} UTC)\n${r.handwritten || r.typed || "(no text)"}`)
      .join("\n\n");
  }

  function status() {
    const n = (sql) => db.prepare(sql).get().n;
    return [
      `${n("SELECT COUNT(*) AS n FROM pages")} handwritten pages with recognised text, in ${n("SELECT COUNT(DISTINCT doc_id) AS n FROM pages")} documents.`,
      `${n("SELECT COUNT(DISTINCT doc_id) AS n FROM doc_text")} PDFs and ebooks read (${n("SELECT COUNT(*) AS n FROM doc_text")} pages); highlights on ${n("SELECT COUNT(*) AS n FROM doc_highlights")} pages.`,
      `Tablet index last received: ${store.meta("last_ingest") || "never"}.`,
      `Library last read from the cloud: ${store.meta("last_catalog") || "never"}.`,
      "reMarkable recognises handwriting in its cloud a few minutes after a page syncs; the tablet sends the new text here after that.",
    ].join("\n");
  }

  return { search, listDocuments, readDocument, recent, status };
}
