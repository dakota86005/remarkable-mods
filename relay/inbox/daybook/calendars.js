// Calendars for the Daybook: fetch each .ics link, read it with Up Next's own
// iCalendar reader (the same code the tablet runs), and colour every event.
//
// A feed that fails keeps its last good copy, so a flaky calendar server never
// empties a page. Event text is never logged.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const ICAL = join(here, "../../../packages/up-next/files/home/root/.local/share/upnext/ical.js");

let reader;
function ical() {
  if (!reader) {
    const ctx = { UPNEXT_MAIN_THREAD: true };
    vm.createContext(ctx);
    vm.runInContext(readFileSync(ICAL, "utf8"), ctx, { filename: "ical.js" });
    reader = ctx;
  }
  return reader;
}

// Sonoran palette for the Gallery 3 screen: [edge, fill]. Text stays black.
export const PALETTE = {
  sky: ["#2f6f9f", "#d6e7f3"],
  sage: ["#4f8a3c", "#ddecd2"],
  ochre: ["#c7781a", "#f7e1bb"],
  bloom: ["#a3366b", "#f3d6e4"],
  clay: ["#b5512f", "#f5d9cc"],
  stone: ["#555555", "#e6e6e6"],
};

// Words in a title that pick its colour, first match wins. A calendar's own
// colour (and "personal": clay) applies when no word matches.
export const DEFAULT_RULES = [
  { words: ["inpatient", "ward", "night float", "call"], color: "ochre" },
  { words: ["lecture", "conference", "didactic", "journal club", "grand rounds"], color: "bloom" },
  { words: ["interview", "well-being", "wellbeing", "retreat"], color: "sage" },
];

// whole words (plurals too): "call" colours "On call" and "Calls", not "Recall" or "Callback"
const wordIn = (t, w) => new RegExp(`(^|[^\\p{L}\\p{N}])${String(w).toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?:e?s)?($|[^\\p{L}\\p{N}])`, "u").test(t);

export function colorFor(title, cal, rules = DEFAULT_RULES) {
  const t = String(title).toLowerCase();
  if (!cal.personal) {
    for (const r of rules) if (r.words.some((w) => wordIn(t, w))) return r.color;
  }
  return cal.color || (cal.personal ? "clay" : "sky");
}

export function readFeed(text, from, to) {
  return ical().upcoming(text, from, to, 5000);
}

const fileFor = (dir, url) => join(dir, "feeds", createHash("sha256").update(url).digest("hex").slice(0, 16) + ".ics");

async function fetchText(url, timeoutMs) {
  const res = await fetch(url.replace(/^webcal:/i, "https:"), { signal: AbortSignal.timeout(timeoutMs), redirect: "follow" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const text = await res.text();
  if (!/BEGIN:VCALENDAR/.test(text)) throw new Error("not a calendar");
  return text;
}

// -> { events: [{s, e, a, t, color, cal}], problems: ["Work: HTTP 404 (kept last copy)"] }
export async function loadEvents(cfg, { from, to, dir, fetchImpl = fetchText, log = () => {} }) {
  const events = [];
  const problems = [];
  mkdirSync(join(dir, "feeds"), { recursive: true });
  for (const cal of cfg.calendars || []) {
    const path = fileFor(dir, cal.url);
    let text = null;
    try {
      text = await fetchImpl(cal.url, 30000);
      writeFileSync(path, text, { mode: 0o600 });
    } catch (err) {
      try {
        text = readFileSync(path, "utf8");
        problems.push(`${cal.name}: ${err.message} (kept last copy)`);
      } catch {
        problems.push(`${cal.name}: ${err.message} (no copy yet)`);
      }
    }
    if (text === null) continue;
    const r = readFeed(text, from, to);
    for (const ev of r.events) events.push({ s: ev.s, e: ev.e, a: ev.a, t: ev.t, cal: cal.name, color: colorFor(ev.t, cal, cfg.rules || DEFAULT_RULES) });
    log(`${cal.name}: ${r.events.length} events in range`);
  }
  events.sort((x, y) => x.s - y.s || y.a - x.a);
  return { events, problems };
}
