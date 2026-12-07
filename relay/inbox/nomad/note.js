// Read a Supernote .note file: pages, their vector strokes (TOTALPATH) and the
// Nomad's own handwriting recognition (RECOGNTEXT). Only what Ocotillo needs.
//
// The container: "note" + "SN_FILE_VER_YYYYNNNN" signature, blocks that are a
// u32 little-endian length then bytes, a footer of <KEY:VALUE> pairs whose
// address is the file's last 4 bytes. PAGE<n> point at page blocks, which point
// at TOTALPATH / RECOGNTEXT blocks. FILE_FEATURE points at the header.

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
    return { pageId: one(p.PAGEID) || k, totalpath, recognition };
  });
  return { signature: sig.slice(4), fileId: one(header.FILE_ID) || "", equipment, device, pages };
}

// the recognised text of a page, or "" (the Nomad's own recognition)
export function pageText(page) {
  const els = page.recognition?.elements || [];
  return els.filter((e) => e.type === "Text").map((e) => e.label || "").join("\n").trim();
}
