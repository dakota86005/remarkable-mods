// Read a Supernote .note file: pages, their vector strokes (TOTALPATH) and the
// Nomad's own handwriting recognition (RECOGNTEXT). Only what Ocotillo needs.
//
// The container: "note" + "SN_FILE_VER_YYYYNNNN" signature, blocks that are a
// u32 little-endian length then bytes, a footer of <KEY:VALUE> pairs whose
// address is the file's last 4 bytes. PAGE<n> point at page blocks, which point
// at TOTALPATH / RECOGNTEXT blocks and at their layers, whose RLE pictures
// tell us what the page really shows. FILE_FEATURE points at the header.
import { decodeRle } from "./bitmap.js";

// page size in pixels and stroke grid (~10 µm units) by device
const DEVICES = {
  N6: { w: 1404, h: 1872, gridW: 11864, gridH: 15819, name: "Nomad" },
};

function u32(b, o) {
  return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] * 0x1000000);
}

function block(b, addr) {
  if (!addr) return null;
  if (addr + 4 > b.length) throw new Error(`block address ${addr} is past the end`);
  const len = u32(b, addr);
  if (addr + 4 + len > b.length) throw new Error(`block at ${addr} runs past the end`);
  return b.subarray(addr + 4, addr + 4 + len);
}

function params(bytes) {
  const out = {};
  const s = new TextDecoder("utf-8", { fatal: false }).decode(bytes);
  for (const m of s.matchAll(/<([^:<>]+):(.*?)>/g)) {
    const [, k, v] = m;
    if (k in out) out[k] = [].concat(out[k], v);
    else out[k] = v;
  }
  return out;
}

const one = (v) => (Array.isArray(v) ? v[0] : v);

export function parseNote(bytes) {
  const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const sig = new TextDecoder().decode(b.subarray(0, 24));
  if (!/^noteSN_FILE_VER_\d{8}$/.test(sig)) throw new Error("not a Supernote .note file");
  const footer = params(block(b, u32(b, b.length - 4)));
  const header = params(block(b, Number(one(footer.FILE_FEATURE))) || new Uint8Array());
  const equipment = one(header.APPLY_EQUIPMENT) || "";
  const device = DEVICES[equipment] || null;
  const pageKeys = Object.keys(footer).filter((k) => /^PAGE\d+$/.test(k))
    .sort((a, c) => Number(a.slice(4)) - Number(c.slice(4)));
  const pages = pageKeys.map((k) => {
    const p = params(block(b, Number(one(footer[k]))));
    const totalpath = block(b, Number(one(p.TOTALPATH) || 0));
    let recognition = null;
    const rt = block(b, Number(one(p.RECOGNTEXT) || 0));
    if (rt && rt.length) {
      try { recognition = JSON.parse(Buffer.from(new TextDecoder().decode(rt), "base64").toString("utf8")); } catch { recognition = null; }
    }
    return { pageId: one(p.PAGEID) || k, totalpath, recognition, style: one(p.PAGESTYLE) || "", ink: device ? pageInk(b, p, device) : null };
  });
  // headings ("titles"): footer TITLE_<page><y><x> -> TITLELEVEL, TITLERECT x,y,w,h (px)
  const titles = [];
  for (const k of Object.keys(footer)) {
    const m = /^TITLE_(\d{4})\d{8}$/.exec(k);
    if (!m) continue;
    for (const addr of [].concat(footer[k])) {
      try {
        const t = params(block(b, Number(addr)));
        const rect = String(one(t.TITLERECT) || "").split(",").map(Number);
        if (rect.length !== 4 || rect.some((v) => !Number.isFinite(v))) continue;
        titles.push({ page: Number(m[1]) - 1, level: Number(one(t.TITLELEVEL)) || 1, rect });
      } catch { /* a heading we can't read is just left out */ }
    }
  }
  // keywords: footer KEYWORD_<page><y> -> KEYWORDPAGE (1-based), KEYWORD (text)
  const keywords = [];
  for (const k of Object.keys(footer)) {
    if (!/^KEYWORD_\d+$/.test(k)) continue;
    for (const addr of [].concat(footer[k])) {
      try {
        const t = params(block(b, Number(addr)));
        const name = String(one(t.KEYWORD) || "").trim();
        const page = Number(one(t.KEYWORDPAGE)) - 1;
        if (name && page >= 0) keywords.push({ page, name });
      } catch { /* a keyword we can't read is just left out */ }
    }
  }
  titles.sort((a, c) => a.page - c.page || a.rect[1] - c.rect[1] || a.rect[0] - c.rect[0]);
  return { signature: sig.slice(4), fileId: one(header.FILE_ID) || "", equipment, device, pages, titles, keywords };
}

// Union of the page's drawing layers as an ink mask, or null when any layer
// can't be read (then the caller trusts the strokes alone).
function pageInk(b, p, device) {
  if ((one(p.ORIENTATION) || "1000") !== "1000") return null; // landscape: not mapped yet
  try {
    const names = String(one(p.LAYERSEQ) || "MAINLAYER").split(",").filter((n) => n && n !== "BGLAYER");
    let ink = null;
    for (const name of names) {
      const addr = Number(one(p[name]) || 0);
      if (!addr) continue;
      const layer = params(block(b, addr));
      if (one(layer.LAYERPROTOCOL) !== "RATTA_RLE") return null;
      const m = decodeRle(block(b, Number(one(layer.LAYERBITMAP) || 0)) || new Uint8Array(), device.w, device.h);
      if (!m) return null;
      if (!ink) ink = m;
      else for (let i = 0; i < m.length; i++) ink[i] |= m[i];
    }
    return ink;
  } catch {
    return null;
  }
}

// The Nomad's recognised words inside a heading's box (x, y, w, h in page px),
// or "". Recognition boxes are in mm.
export function headingText(page, rect, device) {
  const pxPerMm = device.w / (device.gridW / 100);
  const [x, y, w, h] = rect;
  const words = [];
  for (const el of page.recognition?.elements || []) {
    if (el.type !== "Text") continue;
    for (const wd of el.words || []) {
      const bb = wd["bounding-box"];
      if (!bb || !wd.label?.trim()) continue;
      const cx = (bb.x + bb.width / 2) * pxPerMm, cy = (bb.y + bb.height / 2) * pxPerMm;
      if (cx >= x && cx <= x + w && cy >= y && cy <= y + h) words.push(wd.label.trim());
    }
  }
  return words.join(" ");
}

// the recognised text of a page, or "" (the Nomad's own recognition)
export function pageText(page) {
  const els = page.recognition?.elements || [];
  return els.filter((e) => e.type === "Text").map((e) => e.label || "").join("\n").trim();
}
