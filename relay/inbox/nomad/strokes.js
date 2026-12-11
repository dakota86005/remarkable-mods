// Decode a Supernote TOTALPATH block into strokes, and bake its mask erasers.
// Layout (observed on the Nomad, file version 20260016):
//   u32 stroke count, then per stroke: u32 size, then the record:
//   u32 pen, u32 colour, u32 thickness, ... ; 52-byte kind string at 48;
//   "superNoteNote" (52 bytes) + 24 bytes, then
//   u32 n + n × (i32 y, i32 x) in the ~10 µm grid, x measured from the right
//   u32 n + n × u16 pressure (0..4095)
//   u32 n + n × u32 tilt (two u16)
//   u32 n + n × u8 flags, then contour data we don't need.
// Colour 255 is the eraser: a stroke that masks the ink drawn before it.

const MARK = new TextEncoder().encode("superNoteNote");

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

function readStroke(r, device) {
  if (r.length < 100) return null;
  const rv = new DataView(r.buffer, r.byteOffset, r.byteLength);
  const pen = rv.getUint32(0, true), color = rv.getUint32(4, true), thickness = rv.getUint32(8, true);
  const m = find(r, MARK);
  if (m < 0) return null;
  let k = m + 52 + 24;
  const fits = (bytes) => k + bytes <= r.length;
  if (!fits(4)) return null;
  const np = rv.getUint32(k, true); k += 4;
  if (!np || !fits(8 * np + 4)) return null;
  const points = [];
  for (let q = 0; q < np; q++) {
    const y = rv.getInt32(k + 8 * q, true), x = rv.getInt32(k + 8 * q + 4, true);
    points.push([((device.gridW - x) * device.w) / device.gridW, (y * device.h) / device.gridH]);
  }
  k += 8 * np;
  const pc = rv.getUint32(k, true); k += 4;
  if (pc !== np || !fits(2 * pc)) return null;
  const pressure = [];
  for (let q = 0; q < pc; q++) pressure.push(rv.getUint16(k + 2 * q, true));
  return { pen, color, thickness, points, pressure };
}

function segDist2(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const L = dx * dx + dy * dy;
  const t = L === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L));
  const qx = ax + t * dx - px, qy = ay + t * dy - py;
  return qx * qx + qy * qy;
}

// Drop ink points under each eraser stroke (in page px) and split cut strokes.
export function applyErasers(strokes, radius = 9) {
  let ink = [];
  for (const s of strokes) {
    if (s.color !== 255) { ink.push(s); continue; }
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
      if (keep.every(Boolean)) { next.push(t); continue; }
      let run = [];
      keep.push(false);
      keep.forEach((k, i) => {
        if (k) { run.push(i); return; }
        if (run.length >= 2) next.push({ ...t, points: run.map((j) => t.points[j]), pressure: run.map((j) => t.pressure[j]) });
        run = [];
      });
    }
    ink = next;
  }
  return ink;
}
