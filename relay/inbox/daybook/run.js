// One Daybook pass: read the calendars, print this month's book (and next
// month's, late in the month), and put any changed book on the tablet.
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { loadEvents } from "./calendars.js";
import { forecast } from "./weather.js";
import { buildMonth, typeset } from "./book.js";
import { bookPages, iso, midnight } from "./layout.js";
import { findFolder, lookDoc, pageMap, swapPdf } from "./deliver.js";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const QUIET_MS = 10 * 60 * 1000; // leave a book alone while it's being written in

export function loadState(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return { months: {} };
  }
}
export function saveState(path, state) {
  writeFileSync(path + ".new", JSON.stringify(state), { mode: 0o600 });
  renameSync(path + ".new", path);
}

// [year, month] pairs, plus [year, month, "final"] for last month in the first
// days of a new month: one last pass freezes its final day and week pages, so
// the year archive has the pages exactly as they were written on.
export function monthsToPrint(today, nextFrom = 20, finalDays = 3) {
  const y = today.getFullYear(), m = today.getMonth() + 1;
  const out = [];
  if (today.getDate() <= finalDays) out.push(m === 1 ? [y - 1, 12, "final"] : [y, m - 1, "final"]);
  out.push([y, m]);
  if (today.getDate() >= nextFrom) out.push(m === 12 ? [y + 1, 1] : [y, m + 1]);
  return out;
}

export async function runOnce({ cfg, api, dir, today = new Date(), typesetImpl = typeset, fetchFeed, fetchWeather, archiveInk, log = () => {} }) {
  mkdirSync(dir, { recursive: true });
  const statePath = join(dir, "state.json");
  const state = loadState(statePath);
  const months = monthsToPrint(today, cfg.nextMonthFrom ?? 20);
  const [fy, fm] = months[0];
  const [ly, lm] = months[months.length - 1];
  const from = midnight(fy, fm, 1 - 7).getTime();
  const to = midnight(ly, lm + 1, 8).getTime();
  const { events, problems } = await loadEvents(cfg, { from, to, dir, fetchImpl: fetchFeed, log });
  for (const p of problems) log(`calendar: ${p}`);
  const place = cfg.place || { name: "Tempe", lat: 33.4255, lon: -111.94 };
  // Each day's weather is printed the first time it's known, then holds:
  // forecasts are revised all day and would otherwise reprint the book hourly.
  // The first pass of each day takes that day's own forecast once, in place of
  // the week-old guess (the book reprints then anyway, for the month page).
  const fresh = await forecast(place, cfg.timeZone || "America/Phoenix", fetchWeather);
  const weather = (state.weather ||= {});
  const todayIso = iso(today);
  for (const [date, w] of Object.entries(fresh)) if (!weather[date]) weather[date] = w;
  if (fresh[todayIso] && state.weatherDay !== todayIso) {
    weather[todayIso] = fresh[todayIso];
    state.weatherDay = todayIso;
  }
  const keepFrom = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 45);
  for (const date of Object.keys(weather)) if (new Date(date + "T00:00") < keepFrom) delete weather[date];

  const folderName = cfg.folder || "Daybook";
  let folderId = state.folderId && (await lookDoc(api, state.folderId)).state === "live" ? state.folderId : await findFolder(api, folderName);
  if (!folderId) {
    folderId = (await api.putFolder(folderName, { parent: "" }, true)).id;
    log(`made the ${folderName} folder`);
  }
  state.folderId = folderId;

  const results = [];
  for (const [y, m, final] of months) {
    const key = `${y}-${String(m).padStart(2, "0")}`;
    if (final && !state.months[key]?.docId) continue; // never start last month's book late
    const ms = (state.months[key] ||= { frozen: {} });
    const pages = bookPages(y, m);
    let look = ms.docId ? await lookDoc(api, ms.docId) : { state: "missing" };
    if (final && look.state !== "live") continue;
    if (look.state === "trashed") {
      if (!ms.trashedNoted) log(`${key}: the book is in the trash; leaving it be`);
      ms.trashedNoted = true;
      results.push({ key, action: "trashed" });
      continue;
    }
    delete ms.trashedNoted; // back from the trash: say so again if it goes back
    let inked = new Set();
    if (look.state === "live") {
      const map = pageMap(look.doc);
      pages.forEach((p, i) => map[i]?.inked && inked.add(p.label));
      const age = Date.now() - Number(look.doc.meta.lastModified || 0);
      if (age < QUIET_MS && !cfg.ignoreQuiet) {
        results.push({ key, action: "busy" });
        log(`${key}: changed on the tablet ${Math.round(age / 60000)} min ago; trying again later`);
        continue;
      }
    }
    const built = buildMonth(y, m, { events, place, weather, today, frozen: ms.frozen, printed: ms.printed, inked });
    for (const p of built.pages) if (p.frozen && !ms.frozen[p.label]) ms.frozen[p.label] = p.data;
    // what's on the tablet after this pass, for the pages still changing
    const printed = () => {
      ms.printed = {};
      for (const p of built.pages) if (!p.frozen) ms.printed[p.label] = p.data;
    };
    const hash = createHash("sha256").update(JSON.stringify(built.ops)).digest("hex");
    if (look.state === "live" && hash === ms.hash) {
      printed();
      results.push({ key, action: "same" });
      saveState(statePath, state);
      continue;
    }
    const pdf = await typesetImpl(built.ops, cfg.typeset || {});
    const name = `${MONTHS[m - 1]} ${y}`;
    if (look.state === "missing") {
      const ref = await api.putPdf(name, pdf, { parent: folderId, refresh: true });
      ms.docId = ref.id;
      log(`${key}: put ${name} in ${folderName} (${pages.length} pages)`);
      results.push({ key, action: "created" });
    } else {
      try {
        await swapPdf(api, ms.docId, pdf, pages.length);
      } catch (err) {
        if (!err.busy) throw err;
        results.push({ key, action: "busy" });
        log(`${key}: ${err.message}; trying again later`);
        continue;
      }
      log(`${key}: refreshed ${name}; ${inked.size} pages with ink kept as written`);
      results.push({ key, action: "refreshed", inked: inked.size });
    }
    ms.hash = hash;
    printed();
    saveState(statePath, state);
  }
  saveState(statePath, state);

  // Early January: bind last year's books into one archive, once.
  const last = today.getFullYear() - 1;
  const arc = (state.archives ||= {});
  if (cfg.archive !== false && today.getMonth() === 0 && today.getDate() > 3 && !arc[last]?.id && !arc[last]?.none && (arc[last]?.tries || 0) < 3
      && Object.keys(state.months).some((k) => k.startsWith(`${last}-`))) {
    try {
      const { archiveYear } = await import("./archive.js");
      const r = await archiveYear({ cfg, api, dir, state, year: last, fetchFeed, inkImpl: archiveInk, typesetImpl, log });
      arc[last] = r.id ? { id: r.id, at: today.toISOString() } : { none: true, at: today.toISOString() };
      results.push({ key: String(last), action: r.id ? "archived" : "nothing to archive" });
    } catch (err) {
      arc[last] = { tries: (arc[last]?.tries || 0) + 1 };
      log(`archive ${last} failed (try ${arc[last].tries} of 3): ${err.message}`);
    }
    saveState(statePath, state);
  }
  return results;
}
