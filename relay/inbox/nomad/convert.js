// .note bytes -> reMarkable pages (v6 .rm bytes), with stable page ids.
import { createHash } from "node:crypto";
import { parseNote, pageText, headingText } from "./note.js";
import { parseTotalpath, applyErasers, keepShown } from "./strokes.js";
import { dilate } from "./bitmap.js";
import { pageBlocks } from "./page.js";

// RFC 4122 v5 uuid in the URL namespace (same ids as relay/nomad/note2rm.py)
const NS_URL = Buffer.from("6ba7b8119dad11d180b400c04fd430c8", "hex");
export function uuid5(name) {
  const h = createHash("sha1").update(NS_URL).update(name, "utf8").digest();
  h[6] = (h[6] & 0x0f) | 0x50;
  h[8] = (h[8] & 0x3f) | 0x80;
  const x = h.subarray(0, 16).toString("hex");
  return `${x.slice(0, 8)}-${x.slice(8, 12)}-${x.slice(12, 16)}-${x.slice(16, 20)}-${x.slice(20)}`;
}

export function convertNote(bytes, { RmScene, serializeRmScene }) {
  const note = parseNote(bytes);
  if (!note.device) return { note, supported: false, pages: [] };
  const pages = note.pages.map((p) => {
    const raw = p.totalpath ? parseTotalpath(p.totalpath, note.device) : [];
    const drawn = raw.filter((s) => !s.lasso);
    const { w, h } = note.device;
    // The page's own picture is the truth when we have it; erasers otherwise.
    const strokes = p.ink
      ? keepShown(drawn, dilate(p.ink, w, h, 6), w, h).filter((s) => s.color !== 255)
      : applyErasers(drawn, 9);
    const rm = serializeRmScene(new RmScene(pageBlocks(strokes, note.device)));
    return {
      id: uuid5(`nomad:${note.fileId}:${p.pageId}`),
      nomadPageId: p.pageId,
      rm,
      sig: createHash("sha1").update(rm).digest("hex").slice(0, 16),
      strokes: strokes.length,
      skipped: raw.skipped || 0,
      text: pageText(p),
      recognition: p.recognition,
    };
  });
  // headings in reading order, named by the Nomad's own recognition
  const headings = note.titles.filter((t) => pages[t.page]).map((t) => ({
    pageId: pages[t.page].id,
    level: Math.max(0, t.level - 1),
    rect: t.rect,
    name: headingText(note.pages[t.page], t.rect, note.device) || `Heading, page ${t.page + 1}`,
  }));
  // keywords -> reMarkable page tags (one per page and name)
  const seen = new Set();
  const tags = [];
  for (const k of note.keywords) {
    if (!pages[k.page]) continue;
    const key = `${pages[k.page].id}|${k.name}`;
    if (!seen.has(key)) { seen.add(key); tags.push({ pageId: pages[k.page].id, name: k.name }); }
  }
  return { note, supported: true, pages, headings, tags };
}
