// Daybook: calendars, pages, freezing, and delivery against the in-memory cloud.
process.env.TZ = "America/Phoenix";
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { remarkable } from "rmapi-js";
import { loadEvents, colorFor } from "../daybook/calendars.js";
import { bookPages, dayData, drawDay, drawWeek, weekData, fit, isoWeek } from "../daybook/layout.js";
import { buildMonth } from "../daybook/book.js";
import { sunTimes, seasonIn } from "../daybook/sky.js";
import { runOnce, monthsToPrint } from "../daybook/run.js";
import { archiveYear, readInk, relabel, strokeOps } from "../daybook/archive.js";
import { pageMap, readDoc } from "../daybook/deliver.js";
import { makePdf } from "../scripts/daybook-inktest.mjs";

const ICS = (extra = "") => `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nX-WR-CALNAME:Work\r\n` +
  `BEGIN:VEVENT\r\nUID:a\r\nDTSTART;TZID=America/Phoenix:20261202T081500\r\nDTEND;TZID=America/Phoenix:20261202T100000\r\nSUMMARY:FM Interview Day\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nUID:b\r\nDTSTART;VALUE=DATE:20261209\r\nDTEND;VALUE=DATE:20261216\r\nSUMMARY:Inpatient Wards\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nUID:c\r\nDTSTART;TZID=America/Phoenix:20261201T120000\r\nDTEND;TZID=America/Phoenix:20261201T130000\r\nRRULE:FREQ=WEEKLY;BYDAY=TU;COUNT=3\r\nSUMMARY:Noon conference\r\nEND:VEVENT\r\n` +
  extra + `END:VCALENDAR\r\n`;
const place = { name: "Tempe", lat: 33.4255, lon: -111.94 };
const cfgFor = () => ({ calendars: [{ name: "Work", url: "https://example.com/work.ics" }, { name: "Home", url: "webcal://example.com/home.ics", personal: true }] });

test("calendar reader: timed, all-day, repeats, colours, kept copy", async () => {
  const dir = mkdtempSync(join(tmpdir(), "db-"));
  const home = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:h\r\nDTSTART;TZID=America/Phoenix:20261203T090000\r\nDTEND;TZID=America/Phoenix:20261203T100000\r\nSUMMARY:Dentist\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n";
  const feeds = { "https://example.com/work.ics": ICS(), "webcal://example.com/home.ics": home };
  const from = new Date(2026, 10, 24).getTime(), to = new Date(2027, 0, 8).getTime();
  const r = await loadEvents(cfgFor(), { from, to, dir, fetchImpl: async (u) => feeds[u] });
  assert.equal(r.events.length, 6);
  const by = (t) => r.events.filter((e) => e.t === t);
  assert.equal(by("Noon conference").length, 3);
  assert.equal(by("Inpatient Wards")[0].a, 1);
  assert.equal(by("Inpatient Wards")[0].color, "ochre");
  assert.equal(by("Noon conference")[0].color, "bloom");
  assert.equal(by("Dentist")[0].color, "clay");
  assert.equal(new Date(by("FM Interview Day")[0].s).getHours(), 8);
  // a failing feed keeps its last copy
  const again = await loadEvents(cfgFor(), { from, to, dir, fetchImpl: async (u) => { if (u.includes("work")) throw new Error("HTTP 500"); return feeds[u]; } });
  assert.equal(again.events.length, 6);
  assert.match(again.problems[0], /Work: HTTP 500 \(kept last copy\)/);
});

test("colour rules don't recolour a personal calendar", () => {
  assert.equal(colorFor("Call Mom", { personal: true }), "clay");
  assert.equal(colorFor("On call", {}), "ochre");
  assert.equal(colorFor("Clinic", { color: "sage" }), "sage");
});

test("book pages: month, weeks, days in a fixed order", () => {
  const p = bookPages(2026, 12);
  assert.equal(p.length, 1 + 5 + 31);
  assert.equal(p[0].label, "m-2026-12");
  assert.equal(p[1].label, "w-2026-11-30");
  assert.equal(p[2].label, "d-2026-12-01");
  assert.equal(isoWeek(new Date(2026, 11, 2)), 49);
  assert.equal(isoWeek(new Date(2026, 11, 28)), 53);
  assert.equal(bookPages(2027, 2).length, 1 + 4 + 28); // Feb 2027 starts on a Monday
});

test("sky: Tempe sunrise and the winter solstice", () => {
  const s = sunTimes(2026, 12, 2, 33.4255, -111.94, -420);
  assert.ok(Math.abs(s.rise - (7 * 60 + 14)) <= 3, `sunrise ${s.rise}`);
  assert.ok(Math.abs(s.set - (17 * 60 + 20)) <= 3, `sunset ${s.set}`);
  assert.equal(new Date(seasonIn(2026, 12).at).getDate(), 21);
});

test("day page: hours widen for early events, empty day gets a plate, long titles fit", () => {
  const ev = [{ t: "Early rounds", s: new Date(2026, 11, 2, 6).getTime(), e: new Date(2026, 11, 2, 7).getTime(), a: 0, color: "ochre" }];
  const ctx = { events: ev, place, weather: {}, inMonth: () => true };
  const d = dayData(new Date(2026, 11, 2), ctx);
  assert.equal(d.h0, 6);
  assert.equal(d.plate, null);
  assert.ok(dayData(new Date(2026, 11, 5), ctx).plate);
  assert.ok(drawDay(d).length > 50);
  assert.equal(fit("Resident/Fellow Well-Being and more words", 200, 28, 600).endsWith("…"), true);
});

test("freezing: past days and inked days keep their first print", () => {
  const e1 = [{ t: "Old plan", s: new Date(2026, 11, 2, 9).getTime(), e: new Date(2026, 11, 2, 10).getTime(), a: 0, color: "sky" }];
  const e2 = [{ t: "New plan", s: new Date(2026, 11, 2, 9).getTime(), e: new Date(2026, 11, 2, 10).getTime(), a: 0, color: "sky" },
              { t: "New plan", s: new Date(2026, 11, 9, 9).getTime(), e: new Date(2026, 11, 9, 10).getTime(), a: 0, color: "sky" }];
  const first = buildMonth(2026, 12, { events: e1, place, today: new Date(2026, 11, 2) });
  const frozen = {};
  // Dakota writes on Dec 2 and Dec 9 is in the future
  const inked = new Set(["d-2026-12-02", "d-2026-12-09"]);
  const second = buildMonth(2026, 12, { events: e2, place, today: new Date(2026, 11, 2), frozen: { "d-2026-12-02": first.pages[3].data }, inked });
  assert.equal(second.pages[3].label, "d-2026-12-02");
  assert.equal(second.pages[3].data.timed[0].t, "Old plan");
  // the 9th is inked but has no earlier print: it prints once now, then holds
  const nine = second.pages.find((p) => p.label === "d-2026-12-09");
  assert.equal(nine.frozen, true);
  assert.equal(nine.data.timed[0].t, "New plan");
  // a day that's over holds even without ink
  const later = buildMonth(2026, 12, { events: e2, place, today: new Date(2026, 11, 3), frozen: { "d-2026-12-01": first.pages[2].data } });
  assert.equal(later.pages[2].frozen, true);
  assert.equal(later.pages.find((p) => p.label === "m-2026-12").frozen, false);
});

test("which months print", () => {
  assert.deepEqual(monthsToPrint(new Date(2026, 11, 2)), [[2026, 11, "final"], [2026, 12]]);
  assert.deepEqual(monthsToPrint(new Date(2026, 11, 5)), [[2026, 12]]);
  assert.deepEqual(monthsToPrint(new Date(2027, 0, 1)), [[2026, 12, "final"], [2027, 1]]);
  assert.deepEqual(monthsToPrint(new Date(2026, 11, 20)), [[2026, 12], [2027, 1]]);
});

// ---------------------------------------------------------------- cloud

function world() {
  const cloud = new FakeCloud();
  const hosts = testHosts();
  const REAL = { "https://webapp-prod.cloud.remarkable.engineering": hosts.authHost, "https://eu.tectonic.remarkable.com": hosts.rawHost, "https://internal.cloud.remarkable.com": hosts.uploadHost };
  globalThis.fetch = async (url, init) => {
    url = String(url);
    for (const [r, t] of Object.entries(REAL)) if (url.startsWith(r)) url = t + url.slice(r.length);
    return cloud.fetch(url, init);
  };
  return cloud;
}

// what the tablet does: open the book (real page list) and draw on some pages
async function tabletDraws(api, id, pageIdx) {
  const [root, gen, schema] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const i = entries.findIndex((e) => e.id === id);
  const doc = await readDoc(api, entries[i]);
  const n = doc.content.cPages ? doc.content.cPages.original.value : 37;
  const ids = Array.from({ length: n }, (_, k) => `${String(k).padStart(8, "0")}-0000-4000-8000-000000000000`);
  const content = { ...doc.content, pageCount: n, originalPageCount: n,
    cPages: { lastOpened: { timestamp: "1:1", value: ids[0] }, original: { timestamp: "1:1", value: n },
      pages: ids.map((pid, k) => ({ id: pid, idx: { timestamp: "1:2", value: "b" + String.fromCharCode(97 + Math.floor(k / 26)) + String.fromCharCode(97 + (k % 26)) }, redir: { timestamp: "1:2", value: k } })), uuids: [] } };
  delete content.pages; delete content.redirectionPageMap;
  const files = [...doc.files];
  const enc = (s) => new TextEncoder().encode(s);
  const c = await api.raw.putFile(`${id}.content`, enc(JSON.stringify(content)));
  files[files.findIndex((f) => f.id.endsWith(".content"))] = c;
  for (const k of pageIdx) files.push(await api.raw.putFile(`${id}/${ids[k]}.rm`, enc("ink" + k)));
  for (const f of files) if (f[Symbol.asyncDispose]) await f[Symbol.asyncDispose]();
  const item = await api.raw.putEntries(id, files, schema);
  await item[Symbol.asyncDispose]();
  entries[i] = item;
  const r = await api.raw.putEntries("root", entries, 4);
  await r[Symbol.asyncDispose]();
  await api.raw.putRootHash(r.hash, gen);
  return ids;
}

test("delivery: first print, same-skip, refresh keeps ink and page ids, trash respected", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbc-"));
  let feed = ICS();
  const cfg = { ...cfgFor(), calendars: [cfgFor().calendars[0]], ignoreQuiet: true, place };
  const typesetImpl = async (ops) => makePdf(1, ops.length);
  const opts = (today) => ({ cfg, api, dir, today, typesetImpl, fetchFeed: async () => feed, fetchWeather: async () => ({ ok: false }) });

  let r = await runOnce(opts(new Date(2026, 11, 2, 5)));
  assert.deepEqual(r, [{ key: "2026-12", action: "created" }]);
  const doc = () => cloud.items().filter((i) => i.kind === "document" && !i.deleted && i.parent !== "trash");
  assert.equal(doc().length, 1);
  assert.equal(doc()[0].name, "December 2026");
  const folder = cloud.items().find((i) => i.kind === "folder" && i.name === "Daybook");
  assert.ok(folder);

  r = await runOnce(opts(new Date(2026, 11, 2, 6)));
  assert.equal(r[0].action, "same");

  // the tablet opens the book and writes on Dec 2 (page 3) and the month page
  const id = doc()[0].id;
  const ids = await tabletDraws(api, id, [0, 3]);
  feed = ICS("BEGIN:VEVENT\r\nUID:z\r\nDTSTART;TZID=America/Phoenix:20261202T150000\r\nDTEND;TZID=America/Phoenix:20261202T160000\r\nSUMMARY:Added later\r\nEND:VEVENT\r\n");
  r = await runOnce(opts(new Date(2026, 11, 2, 7)));
  assert.deepEqual(r, [{ key: "2026-12", action: "refreshed", inked: 2 }]);
  const [root] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const after = await readDoc(api, entries.find((e) => e.id === id));
  const map = pageMap(after);
  assert.equal(map.length, 37);
  assert.equal(map[3].id, ids[3]);
  assert.ok(map[3].inked && map[0].inked && !map[4].inked);
  assert.equal(doc().length, 1);

  // trashing the book is respected: no new copy appears
  await api.delete({ id, hash: entries.find((e) => e.id === id).hash }, true);
  r = await runOnce(opts(new Date(2026, 11, 3, 7)));
  assert.equal(r[0].action, "trashed");
  assert.equal(doc().length, 0);
});

test("delivery: a book written in a minute ago is left alone", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbq-"));
  const cfg = { calendars: [cfgFor().calendars[0]], place };
  const o = { cfg, api, dir, typesetImpl: async (ops) => makePdf(1, ops.length), fetchFeed: async () => ICS(), fetchWeather: async () => ({ ok: false }) };
  await runOnce({ ...o, today: new Date(2026, 11, 2, 5) });
  const r = await runOnce({ ...o, today: new Date(2026, 11, 2, 6) });
  assert.equal(r[0].action, "busy");
});

test("a revised forecast doesn't reprint the book", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbw-"));
  let hi = 72;
  const fetchWeather = async () => ({ ok: true, json: async () => ({ daily: { time: ["2026-12-02", "2026-12-03"], weather_code: [0, 2], temperature_2m_max: [hi, hi - 1], temperature_2m_min: [49, 48] } }) });
  const o = { cfg: { calendars: [cfgFor().calendars[0]], place, ignoreQuiet: true }, api, dir, typesetImpl: async (ops) => makePdf(1, ops.length), fetchFeed: async () => ICS(), fetchWeather };
  assert.equal((await runOnce({ ...o, today: new Date(2026, 11, 2, 5) }))[0].action, "created");
  hi = 75;
  assert.equal((await runOnce({ ...o, today: new Date(2026, 11, 2, 6) }))[0].action, "same");
});

test("week page: full-width lines, all-day stretches per day, overfull days trimmed", () => {
  const at = (d, h) => new Date(2026, 11, d, h).getTime();
  const events = [
    { t: "Inpatient · Wards", s: new Date(2026, 11, 9).getTime(), e: new Date(2026, 11, 16).getTime(), a: 1, color: "ochre" },
    ...Array.from({ length: 40 }, (_, i) => ({ t: `Busy ${i}`, s: at(8, 6) + i * 60000, e: at(8, 7), a: 0, color: "sky" })),
  ];
  const p = weekData(new Date(2026, 11, 7), { events, place: { lat: 33.4, lon: -111.9 }, inMonth: () => true });
  assert.equal(p.days[2].allday[0].note, "day 1 of 7");
  assert.equal(p.days[6].allday[0].note, "day 5 of 7");
  const ops = drawWeek(p, "w-2026-12-07");
  assert.ok(ops.some((o) => o.k === "t" && /^and \d+ more$/.test(o.t)));
  const bottom = Math.max(...ops.filter((o) => o.k === "l" && o.c === "#000000").map((o) => o.y));
  assert.ok(bottom <= 360 + 1372 + 1, `week rows overflow: ${bottom}`);
});

test("week pages frozen in the first layout still draw in it", () => {
  const day = (n) => ({ name: "MON", num: n, link: null, out: false, items: [{ time: "8:00", t: "Clinic", color: "sky" }] });
  const old = {
    kind: "week", week: 50, title: "December 7 – 13", corner: ["", ""], prev: { text: "‹", link: null }, next: { text: "›", link: null },
    month: "December", monthLabel: "m-2026-12", days: [7, 8, 9, 10, 11, 12, 13].map(day),
    spans: [{ t: "Wards", color: "ochre", a: 2, b: 6, before: false, after: true }], footer: "December 2026",
  };
  const ops = drawWeek(old, "w-2026-12-07");
  assert.ok(ops.some((o) => o.k === "vt" && o.t.startsWith("WARDS")));
});

// ---------------------------------------------------------------- archive

test("archive ink: tablet units land on the page, both paper sizes", () => {
  const line = { tool: 17, color: 0, rgba: null, pts: [-810, 0, 3, 200, 0, 1080, 3, 200, 810, 2160, 3, 200] };
  const [op] = strokeOps(line, [1620, 2160]);
  assert.deepEqual(op.p, [0, 0, 810, 1080, 1620, 2160]);
  assert.equal(op.w, 3);
  assert.equal(op.a, 1);
  const [o2] = strokeOps({ ...line, pts: [-702, 0, 2, 0, 702, 1872, 2, 0] }, [1404, 1872]);
  assert.deepEqual(o2.p, [0, 0, 1620, 2160]);
  const [hl] = strokeOps({ tool: 18, color: 9, rgba: [255, 237, 117, 255], pts: [0, 500, 30, 0] }, [1620, 2160]);
  assert.equal(hl.c, "#ffed75");
  assert.ok(hl.a < 1 && hl.p.length === 4); // a dot becomes a tiny line
  assert.deepEqual(relabel([{ k: "lab", name: "w-2026-11-30" }, { k: "t", t: "x", link: "w-2026-11-30" }, { k: "t", t: "y", link: "d-2026-12-01" }], "2026-12"),
    [{ k: "lab", name: "w-2026-11-30@2026-12" }, { k: "t", t: "x", link: "w-2026-11-30@2026-12" }, { k: "t", t: "y", link: "d-2026-12-01" }]);
});

test("archive: test copy of one month with ink, then the January year archive runs once", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dba-"));
  const cfg = { calendars: [cfgFor().calendars[0]], place, ignoreQuiet: true };
  let typeset = null;
  const typesetImpl = async (ops) => ((typeset = ops), makePdf(1, ops.length));
  const inkImpl = async (files) => files.map(() => ({ paper: [1620, 2160], lines: [{ tool: 17, color: 6, rgba: null, pts: [0, 100, 3, 0, 10, 110, 3, 0] }] }));
  const o = { cfg, api, dir, typesetImpl, fetchFeed: async () => ICS(), fetchWeather: async () => ({ ok: false }), archiveInk: inkImpl };
  await runOnce({ ...o, today: new Date(2026, 11, 5, 5) });
  const book = cloud.items().find((i) => i.kind === "document" && i.name === "December 2026");
  await tabletDraws(api, book.id, [3]);
  const state = JSON.parse(readFileSync(join(dir, "state.json"), "utf8"));
  const r = await archiveYear({ cfg, api, dir, state, year: 2026, only: 12, fetchFeed: o.fetchFeed, inkImpl, typesetImpl });
  assert.equal(r.name, "Daybook archive test · December 2026");
  assert.deepEqual(r.months, [{ m: 12, pages: 37, inked: 1 }]);
  assert.equal(typeset.length, 38); // title page + the book
  assert.ok(typeset[4].some((op) => op.k === "ink" && op.c === "#4e69c9"));
  assert.ok(!typeset[5].some((op) => op.k === "ink"));
  assert.ok(typeset[2].some((op) => op.k === "lab" && op.name.endsWith("@2026-12")));
  // the book itself is untouched
  assert.ok(cloud.items().some((i) => i.id === book.id && i.parent !== "trash"));

  // early January: a final pass on December, then the archive, once
  let res = await runOnce({ ...o, today: new Date(2027, 0, 2, 5) });
  assert.ok(!res.some((x) => x.action === "archived"));
  res = await runOnce({ ...o, today: new Date(2027, 0, 4, 5) });
  assert.ok(res.some((x) => x.key === "2026" && x.action === "archived"));
  assert.ok(cloud.items().some((i) => i.kind === "document" && i.name === "Daybook 2026"));
  res = await runOnce({ ...o, today: new Date(2027, 0, 4, 6) });
  assert.ok(!res.some((x) => x.action === "archived"));
});

test("rm2json reads a real v6 page (needs DAYBOOK_PY wheels)", { skip: !process.env.DAYBOOK_PY }, async () => {
  const [pg] = await readInk([readFileSync(new URL("./fixtures/daybook-ink.rm", import.meta.url))], { wheels: process.env.DAYBOOK_PY });
  assert.deepEqual(pg.paper, [1620, 2160]);
  assert.equal(pg.lines.length, 2); // the eraser stroke is dropped
  assert.deepEqual(pg.lines[0].pts.slice(0, 3), [-810, 0, 3]);
  assert.deepEqual(pg.lines[1].rgba, [255, 237, 117, 255]);
});
