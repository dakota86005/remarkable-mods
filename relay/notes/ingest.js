// Reads an uploaded copy of the tablet's rm-search-index.db (xochitl's own
// handwriting index: FTS5 table `search`, one row per page) into plain rows.
import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";

const SQLITE_MAGIC = Buffer.from("SQLite format 3\0");
const MAX_BYTES = 200 * 1024 * 1024;

export function decodeUpload(buf) {
  // the tablet's BusyBox wget can only post text, so it sends base64 of the gzip
  const head = buf.subarray(0, 8).toString("latin1");
  if (head.startsWith("H4sI") || head.startsWith("U1FMaXRl")) buf = Buffer.from(buf.toString("latin1").replace(/\s+/g, ""), "base64");
  if (buf.length > 2 && buf[0] === 0x1f && buf[1] === 0x8b) buf = gunzipSync(buf, { maxOutputLength: MAX_BYTES });
  if (buf.length < 100 || !buf.subarray(0, 16).equals(SQLITE_MAGIC)) throw new Error("not an SQLite database");
  return buf;
}

const str = (v) => (v == null ? "" : String(v));

export function readIndex(buf) {
  buf = decodeUpload(buf);
  const dir = mkdtempSync(join(tmpdir(), "paper-notes-"));
  const file = join(dir, "index.db");
  writeFileSync(file, buf, { mode: 0o600 });
  try {
    const db = new DatabaseSync(file, { readOnly: true });
    try {
      const cols = new Set(db.prepare("SELECT name FROM pragma_table_info('search')").all().map((r) => r.name));
      if (!cols.has("entryId") || !cols.has("pageId")) throw new Error("no search table in this database");
      const pick = (c) => (cols.has(c) ? c : "NULL");
      const rows = db
        .prepare(
          `SELECT entryId, pageId, ${pick("handwrittenText")} AS hw, ${pick("digitalText")} AS dt,
                  ${pick("title")} AS title, ${pick("tags")} AS tags FROM search`,
        )
        .all();
      let generation = null;
      try {
        const g = db.prepare("SELECT value FROM generation LIMIT 1");
        g.setReadBigInts(true); // nanosecond timestamps don't fit a double
        generation = g.get()?.value ?? null;
      } catch {}
      return {
        generation: generation == null ? null : String(generation),
        rows: rows
          .filter((r) => r.entryId && r.pageId)
          .map((r) => ({
            doc_id: str(r.entryId),
            page_id: str(r.pageId),
            handwritten: str(r.hw).trim(),
            typed: str(r.dt).trim(),
            title: str(r.title).trim(),
            tags: str(r.tags).trim(),
          })),
      };
    } finally {
      db.close();
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
