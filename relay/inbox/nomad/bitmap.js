// Decode a Supernote RATTA_RLE layer bitmap into an ink mask. The Nomad keeps
// a picture of every layer next to its strokes. The picture is what the page
// really shows: strokes that were lasso-deleted, cleared or erased are still in
// TOTALPATH (saves are append-only) but are gone from the picture.
//
// RLE: pairs of (colour code, length). length 0xff = 0x4000 pixels; a length
// with the top bit set is held and combined with the next pair when that pair
// has the same colour, else it stands for ((len & 0x7f) + 1) << 7 pixels;
// otherwise length + 1 pixels. Code 0x62 is transparent background.

const BACKGROUND = 0x62, WHITE = 0x65, SPECIAL = 0xff;

// -> Uint8Array(w*h) with 1 where something is drawn, or null if the data
//    doesn't decode to exactly one page.
export function decodeRle(data, w, h) {
  const total = w * h;
  const mask = new Uint8Array(total);
  let at = 0;
  const put = (code, len) => {
    if (at + len > total) { at = total + 1; return; }
    if (code !== BACKGROUND && code !== WHITE) mask.fill(1, at, at + len);
    at += len;
  };
  let held = null;
  let i = 0;
  for (; i + 1 < data.length && at <= total; i += 2) {
    const code = data[i];
    let len = data[i + 1];
    if (held) {
      const [pc, pl] = held;
      held = null;
      if (code === pc) { put(code, 1 + len + (((pl & 0x7f) + 1) << 7)); continue; }
      put(pc, ((pl & 0x7f) + 1) << 7);
    }
    if (len === SPECIAL) put(code, 0x4000);
    else if (len & 0x80) held = [code, len];
    else put(code, len + 1);
  }
  if (held && at < total) {
    const gap = total - at;
    for (let s = 7; s >= 0; s--) {
      const l = ((held[1] & 0x7f) + 1) << s;
      if (l <= gap) { put(held[0], l); break; }
    }
  }
  return at === total ? mask : null;
}

// grow the mask by r pixels (square), so a point near a drawn edge still counts
export function dilate(mask, w, h, r) {
  const tmp = new Uint8Array(mask.length), out = new Uint8Array(mask.length);
  for (let y = 0; y < h; y++) {
    const row = y * w;
    let last = -1e9;
    for (let x = 0; x < w + r; x++) {
      if (x < w && mask[row + x]) last = x;
      const t = x - r;
      if (t >= 0 && t < w && last >= t - r) tmp[row + t] = 1;
    }
  }
  for (let x = 0; x < w; x++) {
    let last = -1e9;
    for (let y = 0; y < h + r; y++) {
      if (y < h && tmp[y * w + x]) last = y;
      const t = y - r;
      if (t >= 0 && t < h && last >= t - r) out[t * w + x] = 1;
    }
  }
  return out;
}
