// Nomad headings -> betterToc entries. betterToc (a reMarkable mod) keeps a
// notebook's table of contents in <doc>/toc.rm: a fixed 43-byte header, then
// JSON. Entries are keyed "toc:<id>" ({ name, level, targetPageId, afterEntry })
// and ordered as a linked list through afterEntry. Other keys are page
// numbers/ids (built-in entries), "xref:<id>" links, and "_" settings.
//
// Ours are "toc:nomad-<hash>". We only ever add ours and drop ours whose
// Nomad heading is gone; a name or level changed in betterToc is kept, and
// everything else in the file is left as it was (only its order links may be
// rewritten so ours slot in by page).
import { createHash } from "node:crypto";

export const TOC_HEADER = "reMarkable .lines file, version=6".padEnd(43, " ");
const OURS = "toc:nomad-";

export function parseToc(bytes) {
  if (!bytes || !bytes.length) return {};
  const s = new TextDecoder().decode(bytes);
  const at = s.indexOf("{");
  if (at < 0) return {};
  try { return JSON.parse(s.slice(at)); } catch { return null; } // null: unreadable, leave it alone
}

export const serializeToc = (toc) => new TextEncoder().encode(TOC_HEADER + JSON.stringify(toc));

export function headingKey(pageId, h) {
  return OURS + createHash("sha1").update(`${pageId}:${h.rect.join(",")}`).digest("hex").slice(0, 12);
}

// toc: current JSON (or {}); headings: [{ pageId, name, level, rect }] in
// reading order; pageOrder: the notebook's page ids in order.
// -> the new JSON, or null when nothing changes.
export function mergeToc(toc, headings, pageOrder) {
  const pos = new Map(pageOrder.map((id, i) => [id, i]));
  const isEntry = (k) => !k.startsWith("_") && toc[k] && typeof toc[k] === "object";
  // the current order, by following afterEntry from the first entry
  const keys = Object.keys(toc).filter(isEntry);
  const next = new Map();
  let first = null;
  for (const k of keys) {
    const a = toc[k].afterEntry ?? null;
    if (a === null || !(a in toc)) { if (first === null) first = k; else next.set(`orphan:${k}`, k); }
    else next.set(a, k);
  }
  const order = [];
  const seen = new Set();
  for (let k = first; k && !seen.has(k); k = next.get(k)) { order.push(k); seen.add(k); }
  for (const k of keys) if (!seen.has(k)) order.push(k); // anything off the chain keeps its place at the end

  const want = new Map(headings.map((h, i) => [headingKey(h.pageId, h), { ...h, i }]));
  const pageOf = (k) => {
    const e = toc[k] || {};
    if (e.targetPageId && pos.has(e.targetPageId)) return pos.get(e.targetPageId);
    if (pos.has(k)) return pos.get(k);
    if (/^\d+$/.test(k)) return Number(k);
    return null;
  };

  const out = { ...toc };
  let list = order.filter((k) => !k.startsWith(OURS) || want.has(k));
  for (const k of order) if (k.startsWith(OURS) && !want.has(k)) delete out[k];
  for (const [k, h] of want) {
    if (list.includes(k)) continue;
    out[k] = { name: h.name, level: h.level, targetPageId: h.pageId, afterEntry: null };
    const page = pos.get(h.pageId) ?? Infinity;
    // after the last entry on an earlier page (or an earlier heading of ours on this page)
    let at = 0;
    list.forEach((q, i) => {
      const w = want.get(q);
      const p = w ? (pos.get(w.pageId) ?? Infinity) : pageOf(q);
      if (p !== null && (p < page || (p === page && (!w || w.i < h.i)))) at = i + 1;
    });
    list = [...list.slice(0, at), k, ...list.slice(at)];
  }
  list.forEach((k, i) => { out[k] = { ...out[k], afterEntry: i ? list[i - 1] : null }; });
  return JSON.stringify(out) === JSON.stringify(toc) ? null : out;
}
