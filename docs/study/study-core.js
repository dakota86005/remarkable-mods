// Study PDF core: reflow a (two-column) paper into one column on a tablet
// page with a wide note margin. Runs in the browser and in Node: pdf.js,
// pdf-lib and a canvas factory are passed in, nothing is fetched.
//
// Nothing is rasterised in the output. Each column slice is a clipped copy of
// the original page (one Form XObject per source page, drawn once per slice
// under a clip), so text, vector equations and figures stay sharp at any zoom
// and the file stays small.
//
// How a page is read:
//   * every text line (from pdf.js) and every non-text blob (figures, vector
//     drawings, rules; found on a quick low-resolution render with the text
//     blanked out) becomes an "item" with a box;
//   * an item left of the page middle is column 1, one right of it column 2,
//     anything wider "spans" (title, wide figures and tables);
//   * spanning items cut the page into bands; in between, the left column is
//     read before the right one;
//   * slices are placed down the new pages at one scale for the whole paper,
//     split only in gaps between lines, never through a line, equation or
//     figure.
// Scanned pages (no text layer) are read from the render alone.

export const DEVICES = {
  "paper-pro": { name: "reMarkable Paper Pro", w: 540, h: 720 },
  "rm2": { name: "reMarkable 2", w: 540, h: 720 },
  "move": { name: "reMarkable Paper Pro Move", w: 405, h: 720 },
  "scribe": { name: "Kindle Scribe", w: 540, h: 720 },
  "supernote": { name: "Supernote A5 X / Nomad", w: 540, h: 720 },
  "boox-a4": { name: "Boox Note Air / Tab X", w: 540, h: 720 },
  "a4": { name: "A4 paper", w: 595.28, h: 841.89 },
  "letter": { name: "US Letter paper", w: 612, h: 792 },
};

export const DEFAULTS = {
  device: "paper-pro",
  margin: "dots",        // dots | lines | grid | blank
  side: "right",         // right | left
  width: 0.38,           // share of the page given to the margin
  headers: false,        // keep running headers and page numbers
  labels: true,          // "from p. 3" at the top of each margin
};

const RENDER_SCALE = 0.75;   // page render used only to find figures
const EDGE = 0.055;          // top/bottom band for running headers/footers
const MIN_SLICE = 24;        // never leave a source sliver shorter than this
const PIECE_GAP = 5;
const MAX_SCALE = 2;

// ---------- small geometry helpers ----------
const R = (x0, y0, x1, y1) => ({ x0, y0, x1, y1 });
const W = (r) => r.x1 - r.x0;
const H = (r) => r.y1 - r.y0;
const union = (a, b) => R(Math.min(a.x0, b.x0), Math.min(a.y0, b.y0), Math.max(a.x1, b.x1), Math.max(a.y1, b.y1));
const bbox = (items) => items.map((i) => i.r).reduce(union);
const mul = (m, n) => [
  m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
  m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
  m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5],
];
const apply = (m, x, y) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];

function mergedIntervals(rs, pad = 0.5) {
  const iv = rs.map((r) => [r.y0 - pad, r.y1 + pad]).sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const [a, b] of iv) {
    if (out.length && a <= out[out.length - 1][1]) out[out.length - 1][1] = Math.max(out[out.length - 1][1], b);
    else out.push([a, b]);
  }
  return out;
}

// ---------- reading a page ----------

// Text runs from pdf.js, as boxes in viewport space (top-down, points).
function textBoxes(content, vt) {
  const out = [];
  for (const it of content.items) {
    if (!it.str || !it.str.trim() || !it.transform) continue;
    const m = mul(vt, it.transform);
    const fs = Math.hypot(it.transform[2], it.transform[3]) || it.height || 1;
    const w = (it.width || 0) / fs;
    const pts = [[0, -0.22], [w, -0.22], [0, 0.9], [w, 0.9]].map(([x, y]) => apply(m, x, y));
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const r = R(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys));
    if (W(r) <= 0 || H(r) <= 0) continue;
    out.push({ r, str: it.str, fs: H(r) });
  }
  return out;
}

// Join runs that sit on one line and touch (a gap under ~0.6 of the font
// size); the gutter between columns is wider than that, so columns stay apart.
function joinLines(runs) {
  runs.sort((a, b) => a.r.y0 - b.r.y0 || a.r.x0 - b.r.x0);
  const lines = [];
  for (const t of runs) {
    let hit = null;
    for (let k = lines.length - 1; k >= 0 && k >= lines.length - 40; k--) {
      const l = lines[k];
      const ov = Math.min(l.r.y1, t.r.y1) - Math.max(l.r.y0, t.r.y0);
      if (ov < 0.5 * Math.min(H(l.r), H(t.r))) continue;
      const gap = Math.max(t.r.x0 - l.r.x1, l.r.x0 - t.r.x1);
      if (gap < 0.6 * Math.max(l.fs, t.fs)) { hit = l; break; }
    }
    if (hit) { hit.r = union(hit.r, t.r); hit.str += t.str; hit.fs = Math.max(hit.fs, t.fs); }
    else lines.push({ r: { ...t.r }, str: t.str, fs: t.fs });
  }
  return lines;
}

// Dark blobs on a low-resolution render, with text boxes blanked first.
// grid = cell size in points; hgrow widens cells sideways (scanned pages,
// where words must join into lines).
function blobs(img, scale, blank, { grid = 3, hgrow = 0, sx = 2, sy = 2 } = {}) {
  const { data, width, height } = img;
  for (const r of blank) {
    const x0 = Math.max(0, Math.floor((r.x0 - 1) * scale)), x1 = Math.min(width, Math.ceil((r.x1 + 1) * scale));
    const y0 = Math.max(0, Math.floor((r.y0 - 1) * scale)), y1 = Math.min(height, Math.ceil((r.y1 + 1) * scale));
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) data[(y * width + x) * 4 + 3] = 0;
  }
  const cell = Math.max(1, Math.round(grid * scale));
  const gw = Math.ceil(width / cell), gh = Math.ceil(height / cell);
  const g = new Uint8Array(gw * gh);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      if (data[i + 3] === 0) continue;
      const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      if (lum < 225) g[Math.floor(y / cell) * gw + Math.floor(x / cell)] = 1;
    }
  }
  let m = g;
  if (hgrow) {
    m = new Uint8Array(g.length);
    for (let y = 0; y < gh; y++) for (let x = 0; x < gw; x++) {
      if (!g[y * gw + x]) continue;
      for (let d = -hgrow; d <= hgrow; d++) { const xx = x + d; if (xx >= 0 && xx < gw) m[y * gw + xx] = 1; }
    }
  }
  // 8-connected components, one cell of slack (so a figure's parts join)
  const lab = new Int32Array(gw * gh).fill(-1);
  const out = [];
  const stack = [];
  for (let s = 0; s < m.length; s++) {
    if (!m[s] || lab[s] >= 0) continue;
    let x0 = Infinity, y0 = Infinity, x1 = -1, y1 = -1, n = 0;
    lab[s] = out.length; stack.push(s);
    while (stack.length) {
      const p = stack.pop(), px = p % gw, py = (p - px) / gw;
      n++; if (px < x0) x0 = px; if (px > x1) x1 = px; if (py < y0) y0 = py; if (py > y1) y1 = py;
      for (let dy = -sy; dy <= sy; dy++) for (let dx = -sx; dx <= sx; dx++) {
        const qx = px + dx, qy = py + dy;
        if (qx < 0 || qy < 0 || qx >= gw || qy >= gh) continue;
        const q = qy * gw + qx;
        if (m[q] && lab[q] < 0) { lab[q] = out.length; stack.push(q); }
      }
    }
    const k = cell / scale;
    out.push({ r: R(x0 * k, y0 * k, (x1 + 1) * k, (y1 + 1) * k), n });
  }
  return out;
}

async function readPage(page, deps, opts) {
  const vp = page.getViewport({ scale: 1 });
  const PW = vp.width, PH = vp.height;
  const content = await page.getTextContent();
  const runs = textBoxes(content, vp.transform);
  let lines = joinLines(runs);

  // render once, small, to find figures and drawings
  const rv = page.getViewport({ scale: RENDER_SCALE });
  const canvas = deps.createCanvas(Math.ceil(rv.width), Math.ceil(rv.height));
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
  await page.render({ canvasContext: ctx, viewport: rv, canvas, background: "#fff" }).promise;
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height);

  const scanned = lines.length < 8;
  let items;
  if (scanned) {
    lines = blobs(img, RENDER_SCALE, [], { grid: 2, sx: 2, sy: 1 })
      .filter((b) => W(b.r) > 4 && H(b.r) > 3)
      .map((b) => ({ r: b.r, str: "", fs: H(b.r), kind: "line" }));
    // join words of one line (blobs of the same height side by side); the
    // gap between columns is wider than half a line's height
    lines.sort((p, q) => p.r.x0 - q.r.x0);
    for (let changed = true; changed;) {
      changed = false;
      for (let i = 0; i < lines.length && !changed; i++) for (let j = 0; j < lines.length; j++) {
        if (i === j) continue;
        const A = lines[i].r, B = lines[j].r;
        const ha = H(A), hb = H(B);
        if (Math.max(ha, hb) > 1.5 * Math.min(ha, hb)) continue;
        if (Math.min(A.y1, B.y1) - Math.max(A.y0, B.y0) < 0.7 * Math.min(ha, hb)) continue;
        const gap = B.x0 - A.x1;
        if (gap < 0 || gap > 0.5 * Math.min(ha, hb)) continue;
        // two blocks of column text facing each other across the gutter
        if (Math.min(W(A), W(B)) > PW * 0.2) continue;
        lines[i] = { ...lines[i], r: union(A, B), fs: H(union(A, B)) };
        lines.splice(j, 1); changed = true; break;
      }
    }
    items = lines;
  } else {
    const figs = blobs(img, RENDER_SCALE, runs.map((t) => t.r))
      .filter((b) => W(b.r) * H(b.r) >= 16)
      .map((b) => ({ r: b.r, kind: "draw" }));
    items = lines.map((l) => ({ ...l, kind: "line" })).concat(figs);
  }

  if (!opts.headers) {
    items = items.filter((i) => {
      const r = i.r;
      if (r.y1 < PH * EDGE || r.y0 > PH * (1 - EDGE)) return i.kind !== "line" ? H(r) > 18 : false;
      // bare page numbers a little further in
      if (i.kind === "line" && /^\s*([0-9]{1,4}|[ivxlc]{1,6})\s*$/i.test(i.str || "") &&
          ((r.y0 + r.y1) / 2 < PH * 0.12 || (r.y0 + r.y1) / 2 > PH * 0.88)) return false;
      return true;
    });
  }
  return { PW, PH, vt: vp.transform, items, scanned };
}

function splitColumns(PW, items) {
  const mid = PW / 2, tol = PW * 0.03;
  const left = [], right = [], span = [];
  for (const it of items) {
    if (it.r.x1 <= mid + tol) left.push(it);
    else if (it.r.x0 >= mid - tol) right.push(it);
    else span.push(it);
  }
  const n = (a) => a.filter((i) => i.kind === "line").length;
  const nl = n(left), nr = n(right), ns = n(span);
  if (nl < 6 || nr < 6 || ns > nl + nr) return null;
  const gl = Math.max(...left.map((i) => i.r.x1)), gr = Math.min(...right.map((i) => i.r.x0));
  return { left, right, span, gutter: gr > gl ? (gl + gr) / 2 : mid };
}

function makeSlice(pno, rect, members, wide) {
  const iv = mergedIntervals(members.map((m) => m.r));
  const cuts = [];
  for (let k = 0; k + 1 < iv.length; k++) cuts.push((iv[k][1] + iv[k + 1][0]) / 2);
  return { pno, rect, wide, cuts };
}

// Is this stretch between full-width bands really two columns of text, or
// a wide table whose cells happen to fall either side of the middle? Real
// column lines start at the column's left edge (or a paragraph indent).
function looksLikeColumns(left, right, xl, xr) {
  const near = (items, x) => {
    const ls = items.filter((i) => i.kind === "line");
    if (ls.length < 2) return true;
    return ls.filter((i) => i.r.x0 >= x - 3 && i.r.x0 <= x + 22).length >= 0.5 * ls.length;
  };
  return near(left, xl) && near(right, xr);
}

function mode(xs) {
  const c = new Map();
  for (const x of xs) { const k = Math.round(x); c.set(k, (c.get(k) || 0) + 1); }
  let best = null, n = 0;
  for (const [k, v] of c) if (v > n) { best = k; n = v; }
  return best;
}

function slicesOf(pno, info, oneColWide) {
  const { PW, items } = info;
  if (!items.length) return [];
  const cols = splitColumns(PW, items);
  if (!cols) {
    const r = bbox(items);
    return [makeSlice(pno, R(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1), items, oneColWide)];
  }
  const { left, right, span, gutter } = cols;
  const xl = mode(left.filter((i) => i.kind === "line").map((i) => i.r.x0));
  const xr = mode(right.filter((i) => i.kind === "line").map((i) => i.r.x0));
  const bands = mergedIntervals(span.map((i) => i.r), 1);
  const edges = [[-1e9, -1e9], ...bands, [1e9, 1e9]];
  const xl0 = Math.min(...left.map((i) => i.r.x0));
  const xr1 = Math.max(...right.map((i) => i.r.x1));
  // walk down the page: column zones and wide bands, in reading order;
  // a zone that fails the column test joins the wide band around it
  const parts = [];
  for (let k = 0; k + 1 < edges.length; k++) {
    const top = edges[k][1], bottom = edges[k + 1][0];
    const L_ = left.filter((i) => i.r.y0 >= top - 1 && i.r.y1 <= bottom + 1);
    const R_ = right.filter((i) => i.r.y0 >= top - 1 && i.r.y1 <= bottom + 1);
    if (L_.length || R_.length) {
      if (L_.length && R_.length && !info.scanned && !looksLikeColumns(L_, R_, xl, xr)) parts.push({ wide: true, mem: L_.concat(R_) });
      else parts.push({ wide: false, L: L_, R: R_ });
    }
    if (k + 2 < edges.length) {
      const [b0, b1] = edges[k + 1];
      const mem = items.filter((i) => i.r.y0 >= b0 - 1 && i.r.y1 <= b1 + 1);
      if (mem.length) parts.push({ wide: true, mem });
    }
  }
  const merged = [];
  for (const p of parts) {
    const last = merged[merged.length - 1];
    if (p.wide && last && last.wide) last.mem = last.mem.concat(p.mem);
    else merged.push(p.wide ? { wide: true, mem: [...p.mem] } : p);
  }
  const out = [];
  for (const p of merged) {
    if (p.wide) {
      const r = bbox(p.mem);
      out.push(makeSlice(pno, R(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1), p.mem, true));
      continue;
    }
    for (const [mem, x0, x1] of [[p.L, xl0, gutter], [p.R, gutter, xr1]]) {
      if (!mem.length) continue;
      const r = bbox(mem);
      out.push(makeSlice(pno, R(x0 - 1, r.y0 - 1, x1, r.y1 + 1), mem, false));
    }
  }
  return out;
}

// Running heads and feet: lines near the top or bottom whose text (digits
// ignored) comes back on several pages, like "Lane et al. / Journal of
// Hydrology 310 (2005) 253-265".
function dropRunning(infos) {
  if (infos.length < 3) return;
  const key = (i) => (i.str || "").toLowerCase().replace(/[0-9ivxlc]+\b/g, "#").replace(/\s+/g, " ").trim();
  const count = new Map();
  for (const inf of infos) {
    const seen = new Set();
    for (const i of inf.items) {
      if (i.kind !== "line") continue;
      if (i.r.y1 > inf.PH * 0.12 && i.r.y0 < inf.PH * 0.88) continue;
      const k = key(i);
      if (k.length < 4 || seen.has(k)) continue;
      seen.add(k); count.set(k, (count.get(k) || 0) + 1);
    }
  }
  const need = Math.max(2, Math.ceil(infos.length * 0.25));
  for (const inf of infos) {
    inf.items = inf.items.filter((i) => {
      if (i.kind !== "line" || (i.r.y1 > inf.PH * 0.12 && i.r.y0 < inf.PH * 0.88)) return true;
      return (count.get(key(i)) || 0) < need;
    });
  }
}

// ---------- writing ----------

function drawMargin(page, ops, L, style, label, font, blocked = []) {
  const { PDFLib } = ops;
  const { rgb, pushGraphicsState, popGraphicsState, setLineCap, LineCapStyle, setLineWidth,
    setStrokingRgbColor, moveTo, lineTo, stroke } = PDFLib;
  const H_ = L.pageH;
  const y = (t) => H_ - t; // top-down -> PDF
  const x0 = L.marginX0, x1 = L.marginX1;
  const top = L.padTop, bottom = H_ - L.padBottom;
  // wide figures and tables that run across the margin keep it clear
  const free = (t) => !blocked.some(([a, b]) => t > a - 5 && t < b + 5);
  const o = [pushGraphicsState(), setLineWidth(0.4), setStrokingRgbColor(0.55, 0.55, 0.55)];
  const rule = L.side === "right" ? x0 - L.gap / 2 : x1 + L.gap / 2;
  let segs = [[top - 6, bottom + 6]];
  for (const [a, b] of blocked) {
    segs = segs.flatMap(([s0, s1]) => (b + 5 <= s0 || a - 5 >= s1) ? [[s0, s1]] : [[s0, a - 5], [b + 5, s1]].filter(([u, v]) => v - u > 6));
  }
  for (const [s0, s1] of segs) o.push(moveTo(rule, y(s0)), lineTo(rule, y(s1)));
  o.push(stroke());
  const G = L.grid;
  if (style === "dots") {
    o.push(setLineCap(LineCapStyle.Round), setLineWidth(1.15), setStrokingRgbColor(0.42, 0.42, 0.42));
    for (let yy = top + G; yy < bottom; yy += G)
      if (free(yy)) for (let xx = x0 + G / 2; xx < x1; xx += G) o.push(moveTo(xx, y(yy)), lineTo(xx, y(yy)));
    o.push(stroke());
  } else if (style === "lines" || style === "grid") {
    o.push(setLineWidth(0.35), setStrokingRgbColor(0.72, 0.72, 0.72));
    const step = style === "lines" ? G * 1.5 : G;
    for (let yy = top + step; yy < bottom; yy += step) if (free(yy)) o.push(moveTo(x0 + 4, y(yy)), lineTo(x1, y(yy)));
    if (style === "grid") {
      const last = bottom - ((bottom - top - G) % G);
      let runs = [[top + G, last]];
      for (const [a, b] of blocked) {
        runs = runs.flatMap(([s0, s1]) => (b + 5 <= s0 || a - 5 >= s1) ? [[s0, s1]] : [[s0, Math.floor((a - 5 - top) / G) * G + top], [Math.ceil((b + 5 - top) / G) * G + top, s1]].filter(([u, v]) => v - u >= G));
      }
      for (const [s0, s1] of runs) for (let xx = x0 + G / 2; xx < x1; xx += G) o.push(moveTo(xx, y(s0)), lineTo(xx, y(s1)));
    }
    o.push(stroke());
  }
  o.push(popGraphicsState());
  page.pushOperators(...o);
  if (label) page.drawText(label, { x: x0 + 2, y: y(top - 9), size: 6.5, font, color: rgb(0.5, 0.5, 0.5) });
}

async function writeOutline(out, PDFLib, entries) {
  const { PDFName, PDFString, PDFHexString, PDFNumber } = PDFLib;
  const ctx = out.context;
  const pages = out.getPages();
  const build = (list, parentRef) => {
    const refs = list.map(() => ctx.nextRef());
    let total = 0;
    list.forEach((e, i) => {
      const d = new Map();
      const dict = ctx.obj({});
      dict.set(PDFName.of("Title"), PDFHexString.fromText(e.title || " "));
      dict.set(PDFName.of("Parent"), parentRef);
      if (i > 0) dict.set(PDFName.of("Prev"), refs[i - 1]);
      if (i + 1 < list.length) dict.set(PDFName.of("Next"), refs[i + 1]);
      const pg = pages[Math.min(Math.max(e.page, 0), pages.length - 1)];
      dict.set(PDFName.of("Dest"), ctx.obj([pg.ref, PDFName.of("XYZ"), null, null, null]));
      let count = 0;
      if (e.children && e.children.length) {
        const kids = build(e.children, refs[i]);
        dict.set(PDFName.of("First"), kids.refs[0]);
        dict.set(PDFName.of("Last"), kids.refs[kids.refs.length - 1]);
        dict.set(PDFName.of("Count"), PDFNumber.of(kids.total));
        count = kids.total;
      }
      total += 1 + count;
      ctx.assign(refs[i], dict);
    });
    return { refs, total };
  };
  const rootRef = ctx.nextRef();
  const top = build(entries, rootRef);
  ctx.assign(rootRef, ctx.obj({ Type: "Outlines", First: top.refs[0], Last: top.refs[top.refs.length - 1], Count: top.total }));
  out.catalog.set(PDFName.of("Outlines"), rootRef);
}

async function readOutline(doc) {
  let ol;
  try { ol = await doc.getOutline(); } catch { return []; }
  if (!ol) return [];
  const conv = async (list) => {
    const res = [];
    for (const it of list) {
      let pno = null;
      try {
        let dest = it.dest;
        if (typeof dest === "string") dest = await doc.getDestination(dest);
        if (Array.isArray(dest) && dest[0]) {
          pno = typeof dest[0] === "number" ? dest[0] : await doc.getPageIndex(dest[0]);
        }
      } catch { pno = null; }
      const children = it.items && it.items.length ? await conv(it.items) : [];
      if (pno !== null || children.length) res.push({ title: it.title, pno, children });
    }
    return res;
  };
  return conv(ol);
}

/**
 * bytes: Uint8Array of the source PDF.
 * deps: { pdfjs, PDFLib, createCanvas(w,h) }
 * onProgress(done, total, phase)
 * Returns { bytes, pages, sourcePages, scanned, twoColumn }.
 */
export async function makeStudyPdf(bytes, options = {}, deps, onProgress = () => {}) {
  const opts = { ...DEFAULTS, ...options };
  const { pdfjs, PDFLib } = deps;
  const dev = DEVICES[opts.device] || DEVICES[DEFAULTS.device];
  const task = pdfjs.getDocument({ data: bytes.slice(), isEvalSupported: false, ...(deps.docParams || {}) });
  const doc = await task.promise;
  const n = doc.numPages;

  const infos = [];
  let scannedPages = 0;
  for (let p = 1; p <= n; p++) {
    const page = await doc.getPage(p);
    const info = await readPage(page, deps, opts);
    infos.push(info);
    if (info.scanned) scannedPages++;
    page.cleanup();
    onProgress(p, n, "read");
  }
  if (!opts.headers) dropRunning(infos);
  // in a mostly two-column paper, a one-column page (cover, wide abstract)
  // may use the full width rather than shrink into the reading column
  const isTwo = infos.map((inf) => inf.items.length && splitColumns(inf.PW, inf.items) !== null);
  const twoCol = isTwo.filter(Boolean).length;
  const mostlyTwo = twoCol >= Math.max(1, n * 0.5);
  const slices = [];
  infos.forEach((inf, i) => slices.push(...slicesOf(i, inf, mostlyTwo)));
  if (!slices.length) throw new Error("Nothing to place: the PDF looks empty.");

  // layout
  const pageW = dev.w, pageH = dev.h;
  const padX = Math.round(pageW * 0.037), padTop = 26, padBottom = 22, gap = 14;
  const marginW = Math.round((pageW - 2 * padX) * opts.width);
  const colW = pageW - 2 * padX - gap - marginW;
  const L = {
    pageW, pageH, padTop, padBottom, gap, side: opts.side, grid: 18,
    colX: opts.side === "right" ? padX : padX + marginW + gap,
    marginX0: opts.side === "right" ? padX + colW + gap : padX,
    marginX1: opts.side === "right" ? pageW - padX : padX + marginW,
  };
  const narrow = slices.filter((s) => !s.wide).map((s) => W(s.rect)).sort((a, b) => a - b);
  const ref = narrow.length ? narrow[Math.floor(narrow.length / 2)] : Math.max(...slices.map((s) => W(s.rect)));
  const scale = Math.min(colW / ref, MAX_SCALE);
  const fullW = pageW - 2 * padX;

  const src = await PDFLib.PDFDocument.load(bytes, { ignoreEncryption: true, updateMetadata: false });
  const out = await PDFLib.PDFDocument.create();
  const font = await out.embedFont(PDFLib.StandardFonts.Helvetica);
  const srcPages = src.getPages();
  // one copier for all pages, so fonts and images shared between pages are
  // copied once (embedPage per page would copy them again for every page)
  const used = [...new Set(slices.map((s) => s.pno))].sort((a, b) => a - b);
  const boxes = used.map((p) => {
    const mb = srcPages[p].getMediaBox();
    return { left: mb.x, bottom: mb.y, right: mb.x + mb.width, top: mb.y + mb.height };
  });
  const embeddedList = await out.embedPages(used.map((p) => srcPages[p]), boxes, used.map(() => [1, 0, 0, 1, 0, 0]));
  const embedded = new Map(used.map((p, i) => [p, embeddedList[i]]));
  const embed = async (pno) => embedded.get(pno);

  const st = { page: null, y: 0, from: [], first: new Map(), names: new Map() };
  const { pushGraphicsState, popGraphicsState, rectangle, clip, endPath, concatTransformationMatrix, drawObject } = PDFLib;

  const finish = () => {
    if (!st.page) return;
    const ps = [...new Set(st.from)].sort((a, b) => a - b).map((x) => x + 1);
    const label = opts.labels ? (ps.length === 1 ? `from p. ${ps[0]}` : `from pp. ${ps[0]}–${ps[ps.length - 1]}`) : "";
    drawMargin(st.page, { PDFLib }, L, opts.margin, label, font, st.blocked);
  };
  const newPage = () => {
    st.page = out.addPage([pageW, pageH]);
    st.y = padTop; st.from = []; st.names = new Map(); st.blocked = [];
  };
  const place = async (s, y0, y1, sc, x) => {
    const e = await embed(s.pno);
    let name = st.names.get(s.pno);
    if (!name) { name = st.page.node.newXObject("SP", e.ref); st.names.set(s.pno, name); }
    const info = infos[s.pno];
    const w = W(s.rect) * sc, h = (y1 - y0) * sc;
    const tx = x, ty = st.y;
    // page space -> viewport (top-down) -> output (PDF, bottom-up)
    const toOut = [sc, 0, 0, -sc, tx - sc * s.rect.x0, pageH - ty + sc * y0];
    const m = mul(toOut, info.vt);
    st.page.pushOperators(
      pushGraphicsState(),
      rectangle(tx, pageH - ty - h, w, h), clip(), endPath(),
      concatTransformationMatrix(...m),
      drawObject(name),
      popGraphicsState(),
    );
    if (tx < L.colX - 1 || tx + w > L.colX + colW + 1) st.blocked.push([ty, ty + h]);
    st.y += h + PIECE_GAP;
    st.from.push(s.pno);
    if (!st.first.has(s.pno)) st.first.set(s.pno, out.getPageCount() - 1);
  };

  for (let i = 0; i < slices.length; i++) {
    const s = slices[i];
    let sc = scale, x = L.colX, avail = colW;
    if (W(s.rect) * sc > colW + 2) {
      if (s.wide && W(s.rect) * sc * 0.75 > colW) { avail = fullW; x = padX; }
      sc = Math.min(sc, avail / W(s.rect));
    }
    if (!st.page) newPage();
    let y0 = s.rect.y0;
    while (y0 < s.rect.y1 - 0.5) {
      const room = pageH - padBottom - st.y;
      if ((s.rect.y1 - y0) * sc <= room) { await place(s, y0, s.rect.y1, sc, x); break; }
      const fits = s.cuts.filter((c) => c > y0 + MIN_SLICE && (c - y0) * sc <= room && s.rect.y1 - c > MIN_SLICE);
      if (fits.length) {
        const c = Math.max(...fits);
        await place(s, y0, c, sc, x);
        y0 = c; finish(); newPage(); continue;
      }
      if (st.y > padTop + 1) { finish(); newPage(); continue; }
      const sc2 = Math.min(sc, (pageH - padTop - padBottom) / (s.rect.y1 - y0));
      await place(s, y0, s.rect.y1, sc2, x);
      break;
    }
    onProgress(i + 1, slices.length, "write");
  }
  finish();

  // outline: carried over, pointing where each source page now starts
  const ol = await readOutline(doc);
  if (ol.length) {
    const firstFor = (pno) => {
      for (let p = pno; p >= 0; p--) if (st.first.has(p)) return st.first.get(p);
      return 0;
    };
    const conv = (list) => list.map((e) => ({ title: e.title, page: e.pno === null ? 0 : firstFor(e.pno), children: conv(e.children) }));
    try { await writeOutline(out, PDFLib, conv(ol)); } catch { /* outline is a nicety */ }
  }

  let title = "";
  try { title = (await doc.getMetadata()).info?.Title || ""; } catch { /* none */ }
  if (title) out.setTitle(title);
  out.setCreator("Study PDF (free, open source)");
  out.setProducer("pdf-lib");
  await task.destroy();
  const outBytes = await out.save({ useObjectStreams: true });
  return { bytes: outBytes, pages: out.getPageCount(), sourcePages: n, scanned: scannedPages, twoColumn: twoCol };
}
export const _internal = { blobs, readPage, dropRunning, slicesOf, splitColumns };
