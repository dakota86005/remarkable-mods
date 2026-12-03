// Daybook: the second-pass fixes (times that round up, crowded month rows,
// whole-word colours, pages frozen as printed, cloud races, quiet archives,
// the day's own forecast).
process.env.TZ = "America/Phoenix";
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { remarkable } from "rmapi-js";
import { colorFor } from "../daybook/calendars.js";
import { addDays, dayData, drawMonth, iso, monthData, weekData } from "../daybook/layout.js";
import { clock, sunTimes } from "../daybook/sky.js";
import { runOnce } from "../daybook/run.js";
import { readDoc, swapPdf } from "../daybook/deliver.js";
import { makePdf } from "../scripts/daybook-inktest.mjs";

const place = { name: "Tempe", lat: 33.4255, lon: -111.94 };
const ICS = (extra = "") => `BEGIN:VCALENDAR\r\nVERSION:2.0\r\n` +
  `BEGIN:VEVENT\r\nUID:a\r\nDTSTART;TZID=America/Phoenix:20261202T081500\r\nDTEND;TZID=America/Phoenix:20261202T100000\r\nSUMMARY:FM Interview Day\r\nEND:VEVENT\r\n` +
  extra + `END:VCALENDAR\r\n`;
const LATER = "BEGIN:VEVENT\r\nUID:z\r\nDTSTART;TZID=America/Phoenix:20261202T150000\r\nDTEND;TZID=America/Phoenix:20261202T160000\r\nSUMMARY:Added later\r\nEND:VEVENT\r\n";

test("clock: a time that rounds up to the hour never reads :60", () => {
  assert.equal(clock(419.7), "7:00");
  assert.equal(clock(59.6), "1:00");
  assert.equal(clock(719.6), "12:00");
  for (let d = new Date(2026, 0, 1); d.getFullYear() === 2026; d = addDays(d, 1)) {
    const s = sunTimes(2026, d.getMonth() + 1, d.getDate(), place.lat, place.lon, -d.getTimezoneOffset());
    assert.doesNotMatch(clock(s.rise) + " " + clock(s.set), /:60/, iso(d));
  }
});

test("month page: a crowded six-week row still says how many events it can't show", () => {
  // August 2026 has six week rows; two all-day stretches fill both bar tracks
  const day = (d) => new Date(2026, 7, d).getTime();
  const at = (d, h) => new Date(2026, 7, d, h).getTime();
  const events = [
    { t: "Inpatient", s: day(10), e: day(15), a: 1, color: "ochre" },
    { t: "Retreat", s: day(11), e: day(13), a: 1, color: "sage" },
    { t: "Vacation", s: day(12), e: day(14), a: 1, color: "clay" },
    { t: "Clinic", s: at(12, 8), e: at(12, 12), a: 0, color: "sky" },
    { t: "Lecture", s: at(12, 13), e: at(12, 14), a: 0, color: "bloom" },
  ];
  const p = monthData(2026, 8, { events, place, today: new Date(2026, 7, 1) });
  assert.equal(p.rows.length, 6);
  const ops = drawMonth(p, "m-2026-08");
  assert.ok(ops.some((o) => o.t === "+2"), "the 12th says +2");
  const more = ops.find((o) => o.t === "+1 more all day");
  assert.ok(more, "the third stretch is counted");
  assert.ok(more.x > 130 + 1150, "in the week column, clear of Sunday's cell");
});

test("colour words match whole words and their plurals", () => {
  assert.equal(colorFor("On call", {}), "ochre");
  assert.equal(colorFor("Calls (backup)", {}), "ochre");
  assert.equal(colorFor("Recall training", {}), "sky");
  assert.equal(colorFor("Callback with Dr. A", {}), "sky");
  assert.equal(colorFor("Lectures", {}), "bloom");
  assert.equal(colorFor("Inpatient·Wards", {}), "ochre");
  assert.equal(colorFor("Wellbeing", {}), "sage");
  assert.equal(colorFor("x", {}, [{ words: ["c++ (lab)"], color: "sage" }]), "sky"); // odd words don't break the match
  assert.equal(colorFor("c++ (lab) day", {}, [{ words: ["c++ (lab)"], color: "sage" }]), "sage");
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
  const n = 37;
  const ids = Array.from({ length: n }, (_, k) => `${String(k).padStart(8, "0")}-0000-4000-8000-000000000000`);
  const content = { ...doc.content, pageCount: n, originalPageCount: n,
    cPages: { lastOpened: { timestamp: "1:1", value: ids[0] }, original: { timestamp: "1:1", value: n },
      pages: ids.map((pid, k) => ({ id: pid, idx: { timestamp: "1:2", value: "b" + String.fromCharCode(97 + Math.floor(k / 26)) + String.fromCharCode(97 + (k % 26)) }, redir: { timestamp: "1:2", value: k } })), uuids: [] } };
  delete content.pages; delete content.redirectionPageMap;
  const files = [...doc.files];
  const enc = (s) => new TextEncoder().encode(s);
  files[files.findIndex((f) => f.id.endsWith(".content"))] = await api.raw.putFile(`${id}.content`, enc(JSON.stringify(content)));
  for (const k of pageIdx) files.push(await api.raw.putFile(`${id}/${ids[k]}.rm`, enc("ink" + k)));
  for (const f of files) if (f[Symbol.asyncDispose]) await f[Symbol.asyncDispose]();
  const item = await api.raw.putEntries(id, files, schema);
  await item[Symbol.asyncDispose]();
  entries[i] = item;
  const r = await api.raw.putEntries("root", entries, 4);
  await r[Symbol.asyncDispose]();
  await api.raw.putRootHash(r.hash, gen);
}

const docs = (cloud) => cloud.items().filter((i) => i.kind === "document" && !i.deleted && i.parent !== "trash");

test("a page you write on stays as it was printed, even if the calendar changed since", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbp-"));
  let feed = ICS();
  let typeset = null;
  const o = () => ({ cfg: { calendars: [{ name: "Work", url: "https://example.com/w.ics" }], place, ignoreQuiet: true }, api, dir,
    typesetImpl: async (ops) => ((typeset = ops), makePdf(1, ops.length)), fetchFeed: async () => feed, fetchWeather: async () => ({ ok: false }) });
  await runOnce({ ...o(), today: new Date(2026, 11, 2, 5) });
  const id = docs(cloud)[0].id;
  // an event is added, and before the next pass you write on Dec 2 (page 3)
  feed = ICS(LATER);
  await tabletDraws(api, id, [3]);
  const r = await runOnce({ ...o(), today: new Date(2026, 11, 2, 7) });
  const titles = (pg) => typeset[pg].filter((op) => op.k === "t").map((op) => op.t);
  assert.equal(r[0].action, "refreshed"); // the month and week pages take the new event...
  assert.ok(titles(0).includes("Added later"));
  assert.ok(!titles(3).includes("Added later"), "...the page under your ink doesn't");
  assert.ok(titles(3).includes("FM Interview Day"));
  const state = JSON.parse(readFileSync(join(dir, "state.json"), "utf8"));
  assert.ok(state.months["2026-12"].frozen["d-2026-12-02"]);
  assert.ok(!state.months["2026-12"].printed["d-2026-12-02"], "frozen pages leave the printed set");
  assert.ok(state.months["2026-12"].printed["d-2026-12-03"]);
});

test("the cloud moving on mid-refresh is retried; the book itself changing is left for later", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbg-"));
  const cfg = { calendars: [{ name: "Work", url: "https://example.com/w.ics" }], place, ignoreQuiet: true };
  await runOnce({ cfg, api, dir, today: new Date(2026, 11, 2, 5), typesetImpl: async (ops) => makePdf(1, ops.length), fetchFeed: async () => ICS(), fetchWeather: async () => ({ ok: false }) });
  const id = docs(cloud)[0].id;
  const real = api.raw.putRootHash.bind(api.raw);
  // run `during` just before the swap's root goes up, once
  const raceOnce = (during) => {
    let left = 1;
    const wrap = async (...a) => {
      if (left-- > 0) {
        api.raw.putRootHash = real;
        await during();
        api.raw.putRootHash = wrap;
      }
      return real(...a);
    };
    api.raw.putRootHash = wrap;
  };
  // something else (a mail filed, another notebook synced) lands mid-swap: the swap retries and goes through
  raceOnce(() => api.putFolder("Elsewhere", { parent: "" }, true));
  await swapPdf(api, id, makePdf(1, 37), 37);
  assert.ok(cloud.items().some((i) => i.kind === "folder" && i.name === "Elsewhere"), "the other change is kept");
  const [root] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const doc = await readDoc(api, entries.find((e) => e.id === id));
  assert.equal(doc.content.sizeInBytes, String(makePdf(1, 37).length));

  // the tablet writes in this very book mid-swap: hands off
  raceOnce(() => tabletDraws(api, id, [5]));
  await assert.rejects(swapPdf(api, id, makePdf(1, 37), 37), (err) => err.busy && /changed on the tablet/.test(err.message));
  api.raw.putRootHash = real;
  const [root2] = await api.raw.getRootHash();
  const { entries: e2 } = await api.raw.getEntries({ id: "root", hash: root2 });
  const after = await readDoc(api, e2.find((e) => e.id === id));
  assert.ok(after.files.some((f) => f.id.endsWith("00000005-0000-4000-8000-000000000000.rm")), "the tablet's ink is there");
});

test("an archive with no books to bind is noted once, not retried every hour", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbn-"));
  const o = { cfg: { calendars: [{ name: "Work", url: "https://example.com/w.ics" }], place, ignoreQuiet: true }, api, dir,
    typesetImpl: async (ops) => makePdf(1, ops.length), fetchFeed: async () => ICS(), fetchWeather: async () => ({ ok: false }) };
  await runOnce({ ...o, today: new Date(2026, 11, 5, 5) });
  const book = docs(cloud)[0];
  const [root] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  await api.delete({ id: book.id, hash: entries.find((e) => e.id === book.id).hash }, true);
  let res = await runOnce({ ...o, today: new Date(2027, 0, 4, 5) });
  assert.ok(res.some((x) => x.key === "2026" && x.action === "nothing to archive"));
  res = await runOnce({ ...o, today: new Date(2027, 0, 4, 6) });
  assert.ok(!res.some((x) => x.key === "2026"));
  assert.ok(!cloud.items().some((i) => i.name === "Daybook 2026"));
});

test("each day's page takes that day's own forecast once, on the day's first pass", async () => {
  const cloud = world();
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "dbw-"));
  let hi = 60;
  const fetchWeather = async () => ({ ok: true, json: async () => ({ daily: { time: ["2026-12-02", "2026-12-03"], weather_code: [0, 61], temperature_2m_max: [hi, hi], temperature_2m_min: [40, 40] } }) });
  const o = { cfg: { calendars: [{ name: "Work", url: "https://example.com/w.ics" }], place, ignoreQuiet: true }, api, dir,
    typesetImpl: async (ops) => makePdf(1, ops.length), fetchFeed: async () => ICS(), fetchWeather };
  await runOnce({ ...o, today: new Date(2026, 11, 2, 5) });
  const w = () => JSON.parse(readFileSync(join(dir, "state.json"), "utf8")).weather;
  assert.equal(w()["2026-12-03"].hi, 60); // the first guess at tomorrow
  hi = 66;
  await runOnce({ ...o, today: new Date(2026, 11, 2, 6) });
  assert.equal(w()["2026-12-03"].hi, 60); // holds through today
  await runOnce({ ...o, today: new Date(2026, 11, 3, 5) });
  assert.equal(w()["2026-12-03"].hi, 66); // the morning of: its own forecast
  hi = 70;
  await runOnce({ ...o, today: new Date(2026, 11, 3, 6) });
  assert.equal(w()["2026-12-03"].hi, 66); // then holds for the day
  assert.equal(w()["2026-12-02"].hi, 60); // past days never change
});

test("overnight events name the day they end on", () => {
  const at = (d, h) => new Date(2026, 11, d, h).getTime();
  const events = [
    { t: "Night call", s: at(7, 19), e: at(8, 7), color: "ochre" },
    { t: "Late shift", s: at(9, 22), e: at(10, 0), color: "sky" },
  ];
  const ctx = { events, place, weather: {}, inMonth: () => true, today: new Date(2026, 11, 1) };
  assert.equal(dayData(new Date(2026, 11, 7), ctx).timed[0].when, "7:00 – Tue 7:00");
  assert.equal(dayData(new Date(2026, 11, 8), ctx).timed[0].when, "7:00 – Tue 7:00");
  assert.equal(dayData(new Date(2026, 11, 9), ctx).timed[0].when, "10:00 – 12:00");
  const wk = weekData(new Date(2026, 11, 7), ctx);
  assert.equal(wk.days[0].items[0].time, "7:00 – Tue 7:00");
});
