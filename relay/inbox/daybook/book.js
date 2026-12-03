// One month's Daybook: page data (frozen where you've written, fresh
// elsewhere), drawn by layout.js and typeset by Typst into a PDF.
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { copyFileSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { bookPages, dayData, weekData, monthData, drawDay, drawWeek, drawMonth, addDays, iso } from "./layout.js";

const run = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
export const PLATES_DIR = join(here, "../../../packages/nave/files/home/root/.local/share/homescreen/plates");

// When a page stops changing:
//  - a day page once its day is over, or once it carries ink
//  - a week page once its Sunday is over, or once it carries ink
//  - the month page once the month is over (it is for planning ahead, so it keeps
//    up with the calendar even after you write on it)
export function shouldFreeze(page, { today, inked }) {
  const t = iso(today);
  if (page.kind === "day") return iso(page.date) < t || inked.has(page.label);
  if (page.kind === "week") return iso(addDays(page.monday, 6)) < t || inked.has(page.label);
  return false;
}

// `printed` holds each page's data as last put on the tablet: a page that
// freezes (ink found, or its day ended) keeps that print, not today's data,
// so nothing moves under writing done since the last pass.
// -> { pages: [{label, kind, data, frozen}], ops: [[op]] }
export function buildMonth(y, m, { events, place, weather = {}, today, frozen = {}, printed = {}, inked = new Set() }) {
  const inMonth = (d) => d.getFullYear() === y && d.getMonth() === m - 1;
  const ctx = { events, place, weather, inMonth, today };
  const out = [];
  for (const pg of bookPages(y, m)) {
    const freeze = shouldFreeze(pg, { today, inked });
    // a page that should be frozen but was never printed gets printed once now
    let data = freeze ? frozen[pg.label] || printed[pg.label] : null;
    if (!data) data = pg.kind === "day" ? dayData(pg.date, ctx) : pg.kind === "week" ? weekData(pg.monday, ctx) : monthData(y, m, ctx);
    out.push({ label: pg.label, kind: pg.kind, data, frozen: freeze });
  }
  const ops = out.map((p) => (p.kind === "day" ? drawDay(p.data) : p.kind === "week" ? drawWeek(p.data, p.label) : drawMonth(p.data, p.label)));
  return { pages: out, ops };
}

export async function typeset(ops, { typst = "typst", fonts, platesDir = PLATES_DIR } = {}) {
  const work = mkdtempSync(join(tmpdir(), "daybook-"));
  try {
    copyFileSync(join(here, "book.typ"), join(work, "book.typ"));
    mkdirSync(join(work, "plates"));
    for (const f of readdirSync(platesDir)) if (f.endsWith(".png")) copyFileSync(join(platesDir, f), join(work, "plates", f));
    writeFileSync(join(work, "book.json"), JSON.stringify({ pages: ops }));
    const args = ["compile", "--root", work, "--ignore-system-fonts", "--font-path", fonts, join(work, "book.typ"), join(work, "book.pdf")];
    await run(typst, args, { timeout: 120000, maxBuffer: 8 << 20 });
    return new Uint8Array(readFileSync(join(work, "book.pdf")));
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}
