// Decode a Supernote TOTALPATH block into strokes, and bake its mask erasers.
// Layout (observed on the Nomad, file version 20260016):
//   u32 stroke count, then per stroke: u32 size, then the record:
//   u32 pen, u32 colour, u32 thickness, ... ; 52-byte kind string at 48;
//   "superNoteNote" (52 bytes) + 20 bytes, u32 n + n × 24-byte boxes, then
//   u32 n + n × (i32 y, i32 x) in the ~10 µm grid, x measured from the right
//   u32 n + n × u16 pressure (0..4095)
//   u32 n + n × u32 tilt (two u16)
//   u32 n + n × u8 flags, then contour data we don't need.
// Colour 255 is the eraser: a stroke that masks the ink drawn before it.
// Pen 4 with -5 in header word 10 is a lasso path, never drawn.
// Pen 0 records are shapes ("name is not set" in place of "superNoteNote"):
// kind "0001" is a title highlight (two corner points), "0000" a drawn shape
// (a closed outline). They use the same arrays as pen strokes.

const enc = new TextEncoder();
const MARKS = [enc.encode("superNoteNote"), enc.encode("name is not set")];
const KIND_AT = 48;

function find(r, needle) {
  outer: for (let i = 0; i + needle.length <= r.length; i++) {
    for (let j = 0; j < needle.length; j++) if (r[i + j] !== needle[j]) continue outer;
    return i;
  }
  return -1;
}

// Strokes whose record doesn't fit this layout are skipped (counted in
// `skipped`), so one odd stroke can't stop a notebook from coming through.
export function parseTotalpath(d, device) {
  const dv = new DataView(d.buffer, d.byteOffset, d.byteLength);
  const out = [];
  out.skipped = 0;
  if (d.length < 4) return out;
  const n = dv.getUint32(0, true);
  let off = 4;
  for (let s = 0; s < n && off + 4 <= d.length; s++) {
    const size = dv.getUint32(off, true);
    const start = off + 4;
    off = start + size;
    if (off > d.length) { out.skipped += n - s; break; }
    const stroke = readStroke(d.subarray(start, off), device);
    if (stroke) out.push(stroke);
    else out.skipped++;
  }
  return out;
}

// After the "superNoteNote" string: u32 1, four zero u32s, then a u32 count
// of 24-byte boxes (usually 0; some strokes near text boxes carry a few),
// then the point arrays. The point, pressure, tilt and flag arrays must all
// have the same length, which tells us we're reading the right place.
function readStroke(r, device) {
  if (r.length < 100) return null;
  const rv = new DataView(r.buffer, r.byteOffset, r.byteLength);
  const pen = rv.getUint32(0, true), color = rv.getUint32(4, true), thickness = rv.getUint32(8, true);
  const lasso = pen === 4 && rv.getInt32(40, true) === -5;
  let kind = "";
  for (let i = KIND_AT; i < KIND_AT + 52 && r[i]; i++) kind += String.fromCharCode(r[i]);
  let m = -1;
  for (const mark of MARKS) if ((m = find(r, mark)) >= 0) break;
  if (m < 0 || m + 76 > r.length) return null; // text boxes and pictures have no points
  const boxes = rv.getUint32(m + 72, true);
  for (const size of [24, 16, 20, 28, 32]) {
    const got = readArrays(r, rv, m + 76 + boxes * size);
    if (got) return { pen, color, thickness, kind, lasso, ...pointsOf(got, device) };
    if (!boxes) break;
  }
  return null;
}

function readArrays(r, rv, k) {
  const u32 = (o) => (o + 4 <= r.length ? rv.getUint32(o, true) : -1);
  const np = u32(k);
  if (np <= 0 || np > 1e6) return null;
  const pts = k + 4, pAt = pts + 8 * np;
  if (u32(pAt) !== np) return null;
  const tAt = pAt + 4 + 2 * np;
  if (u32(tAt) !== np) return null;
  const fAt = tAt + 4 + 4 * np;
  if (u32(fAt) !== np || fAt + 4 + np > r.length) return null;
  return { np, pts, press: pAt + 4, rv };
}

function pointsOf({ np, pts, press, rv }, device) {
  const points = [], pressure = [];
  for (let q = 0; q < np; q++) {
    const y = rv.getInt32(pts + 8 * q, true), x = rv.getInt32(pts + 8 * q + 4, true);
    points.push([((device.gridW - x) * device.w) / device.gridW, (y * device.h) / device.gridH]);
    pressure.push(rv.getUint16(press + 2 * q, true));
  }
  return { points, pressure };
}

function segDist2(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const L = dx * dx + dy * dy;
  const t = L === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L));
  const qx = ax + t * dx - px, qy = ay + t * dy - py;
  return qx * qx + qy * qy;
}

export const isTitle = (s) => s.pen === 0 && s.kind === "0001" && s.points.length === 2;

// Keep only the parts of strokes the Nomad still shows: points with ink in the
// page's own picture (mask from bitmap.js, already grown by a few pixels).
export function keepShown(strokes, mask, w, h) {
  const out = [];
  for (const s of strokes) {
    if (s.color === 255) { out.push(s); continue; }
    const at = ([x, y]) => {
      const xi = Math.round(x), yi = Math.round(y);
      return xi >= 0 && yi >= 0 && xi < w && yi < h && mask[yi * w + xi] === 1;
    };
    if (isTitle(s)) { // a filled box: is its middle still shaded?
      const [[x0, y0], [x1, y1]] = s.points;
      if (at([(x0 + x1) / 2, (y0 + y1) / 2])) out.push(s);
      continue;
    }
    const keep = s.points.map(([x, y]) => {
      const xi = Math.round(x), yi = Math.round(y);
      return xi >= 0 && yi >= 0 && xi < w && yi < h && mask[yi * w + xi] === 1;
    });
    out.push(...split(s, keep));
  }
  return out;
}

function split(t, keep) {
  if (keep.every(Boolean)) return [t];
  const parts = [];
  let run = [];
  [...keep, false].forEach((k, i) => {
    if (k) { run.push(i); return; }
    if (run.length >= 2) parts.push({ ...t, points: run.map((j) => t.points[j]), pressure: run.map((j) => t.pressure[j]) });
    run = [];
  });
  return parts;
}

// Drop ink points under each eraser stroke (in page px) and split cut strokes.
export function applyErasers(strokes, radius = 9) {
  let ink = [];
  for (const s of strokes) {
    if (s.color !== 255) { ink.push(s); continue; }
    if (!ink.length) continue;
    const shapes = ink.filter((t) => t.pen === 0);
    ink = ink.filter((t) => t.pen !== 0);
    const e = s.points;
    const segs = [];
    for (let i = 0; i + 1 < e.length; i++) segs.push([e[i], e[i + 1]]);
    if (!segs.length && e.length) segs.push([e[0], e[0]]);
    const xs = e.map((p) => p[0]), ys = e.map((p) => p[1]);
    const x0 = Math.min(...xs) - radius, x1 = Math.max(...xs) + radius;
    const y0 = Math.min(...ys) - radius, y1 = Math.max(...ys) + radius;
    const r2 = radius * radius;
    const next = [];
    for (const t of ink) {
      const keep = t.points.map(([x, y]) => !(x >= x0 && x <= x1 && y >= y0 && y <= y1 &&
        segs.some(([a, b]) => segDist2(x, y, a[0], a[1], b[0], b[1]) <= r2)));
      next.push(...split(t, keep));
    }
    ink = [...shapes, ...next];
  }
  return ink;
}
