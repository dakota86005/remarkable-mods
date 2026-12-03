// Daybook year archive: bind a year's monthly books into one "Daybook YYYY"
// PDF with your handwriting flattened onto the pages, so the year can be kept
// as a single file. Runs by itself early in January (see run.js); by hand:
//   node daybook/main.js archive 2026        the whole year
//   node daybook/main.js archive 2026-12     one month, as a test copy
//
// The pages are typeset again from the data saved when each page froze (the
// exact page your ink was written on), and the ink comes from the book's .rm
// page files, read by rm2json.py (rmscene). Nothing on the tablet is changed:
// the archive is a new document next to the monthly books.
import { execFile } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { loadEvents } from "./calendars.js";
import { buildMonth, typeset } from "./book.js";
import { bookPages, midnight } from "./layout.js";
import { findFolder, lookDoc, pageMap } from "./deliver.js";

const run = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const PAGE_W = 1620; // the book's page width in layout px

// ------------------------------------------------------------------ ink

// reMarkable pen colours by colour id (used when a stroke carries no RGBA)
const PEN_COLORS = {
  0: "#000000", 1: "#909090", 2: "#ffffff", 3: "#fbf719", 4: "#00c000", 5: "#ff8fb0",
  6: "#4e69c9", 7: "#b33e39", 8: "#7d7d7d", 9: "#fbf719", 10: "#a1d87d", 11: "#8bd0e5",
  12: "#b782cd", 13: "#f7e851",
};
const HIGHLIGHTERS = new Set([5, 18]);
const PENCILS = new Set([1, 14, 7, 13]);
const SHADER = 23;
const hex = (n) => n.toString(16).padStart(2, "0");

// One stroke from rm2json -> polyline ops in page px. The page fills the
// tablet's width, so one scale serves both axes; x is measured from the middle.
export function strokeOps(line, paper, pageW = PAGE_W) {
  const [uw] = paper;
  const k = pageW / uw;
  let c = PEN_COLORS[line.color] || "#000000";
  if (line.rgba && line.rgba[3] > 0) c = `#${hex(line.rgba[0])}${hex(line.rgba[1])}${hex(line.rgba[2])}`;
  const hl = HIGHLIGHTERS.has(line.tool);
  const a = hl ? 0.35 : line.tool === SHADER ? 0.2 : PENCILS.has(line.tool) ? 0.85 : 1;
  // one width per stroke (the median of its points): a stroke is then a single
  // polyline, which keeps a year of handwriting small and quick to typeset
  const ws = [];
  for (let i = 2; i < line.pts.length; i += 4) ws.push(line.pts[i]);
  ws.sort((x, y) => x - y);
  const w = Math.round(Math.max(hl ? 14 : 0.8, ws[Math.floor(ws.length / 2)] * k) * 2) / 2;
  const p = [];
  let lx = null, ly = null;
  for (let i = 0; i < line.pts.length; i += 4) {
    const x = +((line.pts[i] + uw / 2) * k).toFixed(1), y = +(line.pts[i + 1] * k).toFixed(1);
    if (lx !== null && Math.hypot(x - lx, y - ly) < 1 && i < line.pts.length - 4) continue; // thin out dense points
    p.push(x, y);
    lx = x; ly = y;
  }
  if (p.length === 2) p.push(p[0] + 0.5, p[1]); // a dot
  return [{ k: "ink", p, w, c, a }];
}

export function pageInkOps(page, fallbackPaper = [1404, 1872]) {
  const paper = page.paper || fallbackPaper;
  return page.lines.flatMap((l) => strokeOps(l, paper));
}

// .rm files -> [{paper, lines}] via the Python helper
export async function readInk(files, { python = "python3", wheels }) {
  if (!files.length) return [];
  const work = mkdtempSync(join(tmpdir(), "daybook-ink-"));
  try {
    const paths = files.map((bytes, i) => {
      const p = join(work, `${i}.rm`);
      writeFileSync(p, bytes);
      return p;
    });
    const { stdout } = await run(python, ["-I", join(here, "rm2json.py"), wheels, ...paths], { maxBuffer: 256 << 20, timeout: 300000 });
    return JSON.parse(stdout).pages;
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

// ---------------------------------------------------------------- binding

// A week page sits in two monthly books when the month turns mid-week; give
// each book's copy its own label so links stay inside their month.
export function relabel(ops, key) {
  const fix = (v) => (typeof v === "string" && v.startsWith("w-") ? `${v}@${key}` : v);
  return ops.map((o) => (o.k === "lab" ? { ...o, name: fix(o.name) } : o.link ? { ...o, link: fix(o.link) } : o));
}

export function titlePage(year, months) {
  const ops = [
    { k: "t", x: 130, y: 520, t: "DAYBOOK", s: 30, wt: 600, tr: 12, c: "#b5512f" },
    { k: "t", x: 126, y: 580, t: String(year), s: 240 },
    { k: "l", x: 130, y: 900, w: 1410, c: "#000000", sw: 2 },
  ];
  months.forEach(({ m, pages, inked }, i) => {
    const y = 960 + i * 78;
    const key = `${year}-${String(m).padStart(2, "0")}`;
    ops.push({ k: "t", x: 130, y, t: MONTHS[m - 1], s: 44, link: `m-${key}` });
    ops.push({ k: "t", x: 900, y: y + 10, t: `${pages} pages${inked ? ` · ${inked} written on` : ""}`, s: 28, it: true, c: "#555555", w: 640, al: "right" });
    ops.push({ k: "l", x: 130, y: y + 66, w: 1410, c: "#aaaaaa", sw: 1.5 });
  });
  ops.push({ k: "t", x: 130, y: 2080, t: "BOUND FROM THE MONTHLY BOOKS, INK AS WRITTEN", s: 22, tr: 6, c: "#777777", w: 1410, al: "center" });
  return ops;
}

// -> { pdf, months: [{m, pages, inked}], missing: [m] }
export async function buildArchive({ cfg, api, dir, state, year, only = null, fetchFeed, inkImpl, typesetImpl = typeset, log = () => {} }) {
  const months = only ? [only] : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];
  const from = midnight(year, months[0], 1 - 7).getTime();
  const to = midnight(year, months[months.length - 1] + 1, 8).getTime();
  const { events } = await loadEvents(cfg, { from, to, dir, fetchImpl: fetchFeed, log });
  const place = cfg.place || { name: "Tempe", lat: 33.4255, lon: -111.94 };
  const read = inkImpl || ((files) => readInk(files, cfg.ink || {}));
  const pages = [];
  const done = [];
  const missing = [];
  for (const m of months) {
    const key = `${year}-${String(m).padStart(2, "0")}`;
    const ms = state.months?.[key];
    const look = ms?.docId ? await lookDoc(api, ms.docId) : { state: "missing" };
    if (look.state !== "live") {
      missing.push(m);
      continue;
    }
    const labels = bookPages(year, m);
    const map = pageMap(look.doc);
    const inked = new Set();
    labels.forEach((p, i) => map[i]?.inked && inked.add(p.label));
    const built = buildMonth(year, m, { events, place, weather: state.weather || {}, today: midnight(year, m + 1, 1), frozen: ms.frozen || {}, printed: ms.printed || {}, inked });
    // the ink, page by page
    const want = [];
    labels.forEach((p, i) => {
      if (!map[i]?.inked) return;
      const entry = look.doc.files.find((f) => f.id.endsWith(`${map[i].id}.rm`));
      if (entry) want.push({ i, entry });
    });
    const bytes = [];
    for (const w of want) bytes.push(await api.raw.getHash(w.entry));
    const ink = await read(bytes);
    const ops = built.ops.map((o) => [...o]);
    want.forEach((w, j) => {
      const pg = ink[j];
      if (pg?.error) log(`${key}: page ${w.i + 1}: couldn't read its ink (${pg.error})`);
      if (pg) ops[w.i].push(...pageInkOps(pg, cfg.inkPaper));
    });
    pages.push(...ops.map((o) => relabel(o, key)));
    done.push({ m, pages: ops.length, inked: want.length });
    log(`${key}: ${ops.length} pages, ${want.length} with ink`);
  }
  if (!done.length) return { pdf: null, months: done, missing };
  const pdf = await typesetImpl([titlePage(year, done), ...pages], cfg.typeset || {});
  return { pdf, months: done, missing };
}

// Build and file it in the Daybook folder. Never replaces anything: a second
// run makes a second document.
export async function archiveYear({ cfg, api, dir, state, year, only = null, fetchFeed, inkImpl, typesetImpl, log = () => {} }) {
  const res = await buildArchive({ cfg, api, dir, state, year, only, fetchFeed, inkImpl, typesetImpl, log });
  if (!res.pdf) {
    log(`archive ${year}: no monthly books found`);
    return { ...res, id: null };
  }
  const folderName = cfg.folder || "Daybook";
  const parent = (state.folderId && (await lookDoc(api, state.folderId)).state === "live" && state.folderId) || (await findFolder(api, folderName)) || "";
  const name = only ? `Daybook archive test · ${MONTHS[only - 1]} ${year}` : `Daybook ${year}`;
  const ref = await api.putPdf(name, res.pdf, { parent, refresh: true });
  log(`archive: put "${name}" in ${folderName} (${res.months.reduce((n, x) => n + x.pages, 0) + 1} pages)`);
  return { ...res, id: ref.id, name };
}
