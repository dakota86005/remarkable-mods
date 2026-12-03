// Daybook pages: what each page says (its "data", which can be frozen once you
// have written on it) and how it is drawn (a list of drawing ops in Paper Pro
// pixels, 1620 x 2160, that book.typ turns into a PDF page).
//
// Times are local: the process runs with TZ set to the Daybook's time zone.
import { PALETTE } from "./calendars.js";
import { sunTimes, clock, moonName, quarterIn, seasonIn } from "./sky.js";

const DAY = 86400000;
const L = 130; // left gutter keeps the toolbar clear
const R = 1540;
const CLAY = PALETTE.clay[0];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const SHORT = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
export const PLATES = [
  ["saguaro.png", "SAGUARO"], ["paloverde.png", "PALO VERDE"], ["ocotillo.png", "OCOTILLO"], ["quail.png", "GAMBEL'S QUAIL"],
  ["agave.png", "AGAVE"], ["hummingbird.png", "HUMMINGBIRD"], ["pricklypear.png", "PRICKLY PEAR"], ["cottontail.png", "COTTONTAIL"],
];

// ------------------------------------------------------------ dates

export const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const midnight = (y, m, d) => new Date(y, m - 1, d);
export const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const monday = (d) => addDays(d, -((d.getDay() + 6) % 7));
export function isoWeek(d) {
  const t = addDays(d, 3 - ((d.getDay() + 6) % 7)); // Thursday of this week
  const jan4 = new Date(t.getFullYear(), 0, 4);
  return 1 + Math.round((t - addDays(jan4, -((jan4.getDay() + 6) % 7))) / (7 * DAY));
}
const dayOfYear = (d) => Math.round((d - new Date(d.getFullYear(), 0, 1)) / DAY) + 1;
const hours = (ms, base) => (ms - base) / 3600000;
const offsetMin = (d) => -d.getTimezoneOffset();
const fmtTime = (ms) => {
  const d = new Date(ms);
  return `${((d.getHours() + 11) % 12) + 1}:${String(d.getMinutes()).padStart(2, "0")}`;
};
// "7:00 – 3:30"; an event that runs past midnight names the day it ends on
// ("7:00 – Tue 7:00"), so an overnight call doesn't read as a zero-length one
const fmtSpan = (s, e) => {
  const a = new Date(s), b = new Date(e - 1);
  const later = b.toDateString() !== a.toDateString();
  return `${fmtTime(s)} – ${later ? `${WEEKDAYS[new Date(e).getDay()].slice(0, 3)} ` : ""}${fmtTime(e)}`;
};

// The month book: its page labels in order. Never changes for a month, so the
// page count stays fixed and ink stays on its page when the PDF is swapped.
export function bookPages(y, m) {
  const first = midnight(y, m, 1);
  const last = midnight(y, m + 1, 0);
  const pages = [{ label: `m-${y}-${String(m).padStart(2, "0")}`, kind: "month" }];
  for (let w = monday(first); w <= last; w = addDays(w, 7)) {
    pages.push({ label: `w-${iso(w)}`, kind: "week", monday: w });
    for (let i = 0; i < 7; i++) {
      const d = addDays(w, i);
      if (d.getMonth() === m - 1) pages.push({ label: `d-${iso(d)}`, kind: "day", date: d });
    }
  }
  return pages;
}

// ------------------------------------------------------------ data

const onDay = (ev, d) => ev.s < addDays(d, 1).getTime() && ev.e > d.getTime();

function alldayFor(events, d) {
  return events.filter((ev) => ev.a && onDay(ev, d)).map((ev) => {
    const n = Math.round((ev.e - ev.s) / DAY);
    const k = Math.round((d.getTime() - ev.s) / DAY) + 1;
    return { t: ev.t, color: ev.color, sub: n > 1 ? `day ${k} of ${n}` : "" };
  });
}

export function dayData(d, ctx) {
  const { events, place, weather, inMonth } = ctx;
  const base = d.getTime();
  const timed = events.filter((ev) => !ev.a && onDay(ev, d)).map((ev) => ({
    t: ev.t, color: ev.color,
    s: Math.max(0, hours(ev.s, base)), e: Math.min(24, hours(ev.e, base)),
    when: fmtSpan(ev.s, ev.e),
  }));
  let h0 = 8, h1 = 18;
  for (const ev of timed) {
    h0 = Math.min(h0, Math.floor(ev.s));
    h1 = Math.max(h1, Math.ceil(ev.e));
  }
  h0 = Math.max(0, h0);
  h1 = Math.min(24, Math.max(h1, h0 + 6));
  const sun = sunTimes(d.getFullYear(), d.getMonth() + 1, d.getDate(), place.lat, place.lon, offsetMin(d));
  const w = weather && weather[iso(d)];
  const prev = addDays(d, -1), next = addDays(d, 1);
  const allday = alldayFor(events, d);
  const plate = timed.length === 0 && allday.length === 0 ? PLATES[dayOfYear(d) % PLATES.length] : null;
  return {
    kind: "day", date: iso(d), weekday: WEEKDAYS[d.getDay()].toUpperCase(),
    title: `${MONTHS[d.getMonth()]} ${d.getDate()}`, month: MONTHS[d.getMonth()],
    monthLabel: `m-${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`,
    week: isoWeek(d), weekLabel: `w-${iso(monday(d))}`, doy: dayOfYear(d),
    corner: [
      w ? `${w.sky} ${w.hi}° / ${w.lo}° · ${place.name}` : place.name,
      `Sunrise ${clock(sun.rise)} · Sunset ${clock(sun.set)}`,
      moonName(base + 12 * 3600000),
    ],
    prev: { text: `‹ ${WEEKDAYS[prev.getDay()]}`, link: inMonth(prev) ? `d-${iso(prev)}` : null },
    next: { text: `${WEEKDAYS[next.getDay()]} ›`, link: inMonth(next) ? `d-${iso(next)}` : null },
    allday, timed, h0, h1, plate,
  };
}

export function weekData(mon, ctx) {
  const { events, place, inMonth } = ctx;
  const sun = (mon2) => sunTimes(mon2.getFullYear(), mon2.getMonth() + 1, mon2.getDate(), place.lat, place.lon, offsetMin(mon2));
  const s = sun(mon);
  const end = addDays(mon, 7);
  const q = quarterIn(mon.getTime(), end.getTime());
  // multi-day all-day stretches (rotations, call blocks, vacations)
  const spans = [];
  for (const ev of events) {
    if (!ev.a || Math.round((ev.e - ev.s) / DAY) < 2) continue;
    if (ev.e <= mon.getTime() || ev.s >= end.getTime()) continue;
    spans.push(ev);
  }
  const days = [];
  for (let i = 0; i < 7; i++) {
    const d = addDays(mon, i);
    const allday = [];
    const items = [];
    for (const ev of spans) {
      if (!onDay(ev, d)) continue;
      const n = Math.round((ev.e - ev.s) / DAY);
      const k = Math.round((d.getTime() - ev.s) / DAY) + 1;
      allday.push({ t: ev.t, color: ev.color, note: `day ${k} of ${n}` });
    }
    for (const ev of events) {
      if (!onDay(ev, d)) continue;
      if (ev.a) {
        if (Math.round((ev.e - ev.s) / DAY) <= 1) allday.push({ t: ev.t, color: ev.color, note: "all day" });
      } else if (ev.s >= d.getTime()) items.push({ time: fmtSpan(ev.s, ev.e), t: ev.t, color: ev.color });
    }
    days.push({ name: SHORT[d.getDay()], num: d.getDate(), link: inMonth(d) ? `d-${iso(d)}` : null, out: !inMonth(d), allday, items });
  }
  const sunday = addDays(mon, 6);
  const span = mon.getMonth() === sunday.getMonth()
    ? `${MONTHS[mon.getMonth()]} ${mon.getDate()} – ${sunday.getDate()}`
    : `${MONTHS[mon.getMonth()].slice(0, 3)} ${mon.getDate()} – ${MONTHS[sunday.getMonth()].slice(0, 3)} ${sunday.getDate()}`;
  const mid = inMonth(mon) ? mon : sunday;
  return {
    kind: "week", week: isoWeek(mon), title: span,
    corner: [`Sunrise ${clock(s.rise)} · Sunset ${clock(s.set)}`, q ? `${q.name} ${WEEKDAYS[new Date(q.at).getDay()]}` : ""],
    prev: { text: `‹ Week ${isoWeek(addDays(mon, -7))}`, link: inMonth(addDays(mon, -1)) ? `w-${iso(addDays(mon, -7))}` : null },
    next: { text: `Week ${isoWeek(end)} ›`, link: inMonth(end) ? `w-${iso(end)}` : null },
    month: MONTHS[mid.getMonth()], monthLabel: `m-${mid.getFullYear()}-${String(mid.getMonth() + 1).padStart(2, "0")}`,
    days, footer: `${MONTHS[mid.getMonth()]} ${mid.getFullYear()}`,
  };
}

export function monthData(y, m, ctx) {
  const { events, place, today } = ctx;
  const first = midnight(y, m, 1), last = midnight(y, m + 1, 0);
  const rows = [];
  for (let w = monday(first); w <= last; w = addDays(w, 7)) {
    const end = addDays(w, 7);
    const cells = [];
    for (let i = 0; i < 7; i++) {
      const d = addDays(w, i);
      const out = d.getMonth() !== m - 1;
      const timed = out ? [] : events.filter((ev) => !ev.a && ev.s >= d.getTime() && ev.s < addDays(d, 1).getTime()).map((ev) => ({ t: ev.t, color: ev.color }));
      cells.push({ num: d.getDate(), out, link: out ? null : `d-${iso(d)}`, today: !out && today && iso(d) === iso(today), timed });
    }
    const bars = [];
    for (const ev of events) {
      if (!ev.a || ev.e <= w.getTime() || ev.s >= end.getTime()) continue;
      const a = Math.max(0, Math.round((ev.s - w.getTime()) / DAY));
      const b = Math.min(6, Math.round((ev.e - w.getTime()) / DAY) - 1);
      if (b < a) continue;
      bars.push({ t: ev.t, color: ev.color, a, b, cont: ev.s < w.getTime() });
    }
    rows.push({ week: isoWeek(w), link: `w-${iso(w)}`, cells, bars });
  }
  const s1 = sunTimes(y, m, 1, place.lat, place.lon, offsetMin(first));
  const s2 = sunTimes(y, m, last.getDate(), place.lat, place.lon, offsetMin(last));
  const gain = Math.round((s2.set - s2.rise) - (s1.set - s1.rise));
  const sol = seasonIn(y, m);
  const turn = sol ? `${sol.name} on the ${ordinal(new Date(sol.at).getDate())}` : null;
  const q = quarterIn(first.getTime(), addDays(last, 1).getTime());
  const fulls = [];
  for (let d = first; d <= last; d = addDays(d, 1)) {
    const f = quarterIn(d.getTime(), addDays(d, 1).getTime());
    if (f && f.name === "Full moon") fulls.push(d.getDate());
  }
  return {
    kind: "month", year: y, title: MONTHS[m - 1],
    corner: [
      fulls.length ? `Full moon on the ${ordinal(fulls[0])}` : q ? `${q.name} on the ${ordinal(new Date(q.at).getDate())}` : "",
      turn || (gain === 0 ? "Days hold steady this month" : `Days ${gain > 0 ? "grow" : "shrink"} ${Math.abs(gain)} minutes this month`),
    ],
    prev: `‹ ${MONTHS[(m + 10) % 12]}`, next: `${MONTHS[m % 12]} ›`,
    rows, footer: `${MONTHS[m - 1]} ${y}`,
  };
}

const ordinal = (n) => n + (n % 10 === 1 && n !== 11 ? "st" : n % 10 === 2 && n !== 12 ? "nd" : n % 10 === 3 && n !== 13 ? "rd" : "th");

// ------------------------------------------------------------ drawing

// EB Garamond runs about 0.45 em a character (0.5 semibold): a single-line box
// (one with a height) gets its text cut to fit with an ellipsis, not wrapped.
export function fit(t, w, s, wt) {
  const max = Math.floor(w / (s * (wt === 600 ? 0.5 : 0.45)));
  return t.length <= max ? t : t.slice(0, Math.max(1, max - 1)).trimEnd() + "…";
}
const T = (x, y, t, o = {}) => {
  const op = { k: "t", x, y, t: String(t), s: 28, ...o };
  if (op.w && op.h && op.h < op.s * 1.6) op.t = fit(op.t, op.w, op.s, op.wt);
  return op;
};
const RULE = (x, y, w, o = {}) => ({ k: "l", x, y, w, c: "#000000", sw: 2, ...o });
const HAIR = (x, y, w) => ({ k: "l", x, y, w, c: "#aaaaaa", sw: 1.5 });
const LABEL = (x, y, t, o = {}) => T(x, y, t, { s: 22, wt: 600, tr: 6, c: "#555555", ...o });
const tone = (c) => PALETTE[c] || PALETTE.sky;

function header(ops, kicker, big, corner, nav) {
  ops.push(T(L, 92, kicker, { s: 26, wt: 600, tr: 8, c: CLAY }));
  ops.push(T(L - 4, 118, big, { s: 100 }));
  corner.forEach((t, i) => t && ops.push(T(R - 700, 100 + i * 38, t, { w: 700, al: "right", it: i > 0, c: "#333333" })));
  const [left, mid, right] = nav;
  ops.push(T(L, 266, left.text, { link: left.link, c: left.link ? "#000000" : "#888888" }));
  ops.push(...mid);
  ops.push(T(R - 400, 266, right.text, { w: 400, al: "right", link: right.link, c: right.link ? "#000000" : "#888888" }));
  ops.push(RULE(L, 322, R - L));
}

const foot = (t) => T(L, 2080, t, { w: R - L, al: "center", s: 24, c: "#777777", tr: 6 });

export function drawDay(p) {
  const ops = [{ k: "lab", name: `d-${p.date}` }];
  header(ops, p.weekday, p.title, p.corner, [p.prev, [
    T(L, 262, `WEEK ${p.week}`, { w: 600, al: "right", s: 22, wt: 600, tr: 6, link: p.weekLabel, x: 520 }),
    T(1140, 262, "·", { s: 22 }),
    T(1170, 262, p.month.toUpperCase(), { s: 22, wt: 600, tr: 6, link: p.monthLabel }),
  ], p.next]);
  ops.push(LABEL(L, 352, "ALL DAY"));
  if (p.allday.length === 0) ops.push(T(L + 170, 350, "Nothing all day", { s: 26, it: true, c: "#999999" }));
  p.allday.slice(0, 2).forEach((b, i) => {
    const [edge, fill] = tone(b.color);
    ops.push({ k: "r", x: L + 170, y: 344 + i * 56, w: R - L - 170, h: 46, fill, lw: 9, lc: edge });
    ops.push(T(L + 194, 350 + i * 56, b.t, { s: 27, wt: 600, w: R - L - 520, h: 40 }));
    if (b.sub) ops.push(T(R - 330, 350 + i * 56, b.sub, { s: 26, it: true, c: "#333333", w: 310, al: "right" }));
  });
  if (p.allday.length > 2) ops.push(T(L + 170, 456, `and ${p.allday.length - 2} more`, { s: 24, it: true, c: "#555555" }));
  ops.push(RULE(L, 440 + (p.allday.length > 2 ? 30 : 0), R - L));

  const top = 560, bot = 1990, colL = L + 95, colR = 900;
  const ph = (bot - top) / (p.h1 - p.h0);
  ops.push(LABEL(L, 486, "SCHEDULE"));
  if (p.plate) {
    ops.push({ k: "img", x: L + 20, y: top, w: colR - L - 40, h: bot - top - 130, src: p.plate[0] });
    ops.push(T(L, bot - 92, p.plate[1], { w: colR - L, al: "center", s: 26, wt: 600, tr: 8 }));
    ops.push(T(L, bot - 50, "Nothing on the calendar. A clear day.", { w: colR - L, al: "center", s: 28, it: true, c: "#555555" }));
  } else {
    for (let h = p.h0; h <= p.h1; h++) {
      const y = top + (h - p.h0) * ph;
      ops.push(T(L, y - 16, `${((h + 11) % 12) + 1} ${h >= 12 && h < 24 ? "PM" : "AM"}`, { s: 24, c: "#555555" }));
      ops.push(HAIR(colL, y, colR - colL));
      if (h < p.h1) ops.push({ k: "l", x: colL, y: y + ph / 2, w: colR - colL, c: "#bbbbbb", sw: 2, dash: true });
    }
    // overlaps: the first lane runs full width, later ones sit inset on top of it
    const placed = [];
    for (const ev of p.timed) {
      let lane = 0;
      while (placed.some((q) => q.lane === lane && q.s < ev.e && ev.s < q.e)) lane++;
      placed.push({ ...ev, lane });
    }
    for (const ev of placed) {
      const full = colR - colL - 14;
      const inset = Math.min(ev.lane, 2) * full * 0.3;
      const x = colL + 14 + inset, w = full - inset - 6;
      const s = Math.max(ev.s, p.h0), e = Math.min(ev.e, p.h1);
      const y = top + (s - p.h0) * ph + 4;
      const h = Math.max(36, (e - s) * ph - 8);
      const [edge, fill] = tone(ev.color);
      ops.push({ k: "r", x, y, w, h, fill, st: edge, sw: 2, lw: 9, lc: edge, rad: 4 });
      if (h < 80) {
        ops.push(T(x + 22, y + 4, `${ev.t}`, { s: 28, wt: 600, w: w - 250, h: Math.min(h - 6, 36) }));
        ops.push(T(x + w - 230, y + 6, ev.when, { s: 24, it: true, c: "#333333", w: 220, al: "right" }));
      } else {
        ops.push(T(x + 22, y + 8, ev.t, { s: 31, wt: 600, w: w - 36, h: Math.min(h - 50, 76) }));
        ops.push(T(x + 22, y + 8 + (h > 140 && ev.t.length > 34 ? 76 : 38), ev.when, { s: 25, it: true, c: "#333333" }));
      }
    }
  }
  ops.push({ k: "v", x: 930, y: 500, h: 1490, c: "#000000", sw: 2 });
  const x0 = 980;
  ops.push(LABEL(x0, 486, "TO DO"));
  let y = 560;
  for (let i = 0; i < 11; i++) {
    ops.push({ k: "o", x: x0, y: y + 18, d: 34, c: "#555555", sw: 2.5 });
    ops.push(HAIR(x0 + 56, y + 60, R - x0 - 56));
    y += 76;
  }
  y += 30;
  ops.push(LABEL(x0, y, "NOTES"));
  for (y += 70; y < 1990; y += 70) ops.push(HAIR(x0, y, R - x0));
  ops.push(foot(`DAYBOOK · WEEK ${p.week} · DAY ${p.doy}`));
  return ops;
}

export function drawWeek(p, label) {
  if (p.spans) return drawWeekV1(p, label);
  const ops = [{ k: "lab", name: label }];
  header(ops, `WEEK ${p.week}`, p.title, p.corner, [p.prev, [
    T(L, 262, p.month.toUpperCase(), { w: R - L, al: "center", s: 22, wt: 600, tr: 6, link: p.monthLabel }),
  ], p.next]);
  // Each day gets one full-width line per event, so titles are readable; busy
  // days get taller rows, quiet days give their room back as writing lines.
  const top = 360, total = 1372, minh = 136, lh = 50, pad = 18;
  const NX = 1220; // notes column
  const show = p.days.map((d) => d.allday.length + d.items.length); // lines per day
  const heights = () => show.map((n) => Math.max(minh, pad * 2 + n * lh));
  let h = heights();
  while (h.reduce((a, b) => a + b, 0) > total) {
    const i = show.indexOf(Math.max(...show));
    if (show[i] <= 2) break;
    show[i]--;
    h = heights();
  }
  const spare = Math.max(0, total - h.reduce((a, b) => a + b, 0));
  h = h.map((x) => x + spare / 7);
  let y = top;
  p.days.forEach((d, i) => {
    const c = d.out ? "#aaaaaa" : "#000000";
    ops.push(T(L, y + 14, d.name, { s: 24, wt: 600, tr: 6, c, link: d.link }));
    ops.push(T(L - 2, y + 40, d.num, { s: 72, c, link: d.link }));
    const rows = [...d.allday.map((a) => ({ ...a, bar: true })), ...d.items];
    const n = rows.length > show[i] ? show[i] - 1 : rows.length;
    rows.slice(0, n).forEach((ev, k) => {
      const [edge, fill] = tone(ev.color);
      const ey = y + pad + k * lh;
      if (ev.bar) {
        ops.push({ k: "r", x: 320, y: ey, w: NX - 340, h: 42, fill, lw: 9, lc: edge });
        ops.push(T(344, ey + 2, ev.t, { s: 28, wt: 600, w: NX - 340 - 200, h: 40 }));
        ops.push(T(NX - 200, ey + 4, ev.note, { s: 24, it: true, c: "#333333", w: 170, al: "right" }));
      } else {
        ops.push(T(320, ey + 4, ev.time, { s: 24, it: true, c: "#333333", w: 220 }));
        ops.push({ k: "r", x: 550, y: ey, w: NX - 570, h: 42, fill, lw: 7, lc: edge });
        ops.push(T(568, ey + 2, ev.t, { s: 28, wt: 600, w: NX - 600, h: 40 }));
      }
    });
    if (n < rows.length) ops.push(T(568, y + pad + n * lh + 4, `and ${rows.length - n} more`, { s: 24, it: true, c: "#555555" }));
    for (let ly = y + 60; ly < y + h[i] - 20; ly += 56) ops.push(HAIR(NX + 20, ly, R - NX - 20));
    y += h[i];
    ops.push(i < 6 ? HAIR(L, y, R - L) : RULE(L, y, R - L));
  });
  ops.push({ k: "v", x: NX, y: top, h: total, c: "#cccccc", sw: 2 });
  y = top + total + 40;
  ops.push(LABEL(L, y, "THIS WEEK"));
  for (y += 70; y < 2010; y += 70) ops.push(HAIR(L, y, R - L));
  ops.push(foot(`DAYBOOK · ${p.footer.toUpperCase()}`));
  return ops;
}

// The first week layout (2026-12-02). Pages frozen in it keep it, so ink stays
// over the same boxes it was written on.
function drawWeekV1(p, label) {
  const ops = [{ k: "lab", name: label }];
  header(ops, `WEEK ${p.week}`, p.title, p.corner, [p.prev, [
    T(L, 262, p.month.toUpperCase(), { w: R - L, al: "center", s: 22, wt: 600, tr: 6, link: p.monthLabel }),
  ], p.next]);
  const top = 360, rowh = 196;
  p.days.forEach((d, i) => {
    const y = top + i * rowh;
    const c = d.out ? "#aaaaaa" : "#000000";
    ops.push(T(L, y + 14, d.name, { s: 24, wt: 600, tr: 6, c, link: d.link }));
    ops.push(T(L - 2, y + 40, d.num, { s: 72, c, link: d.link }));
    d.items.slice(0, 4).forEach((ev, k) => {
      const [edge, fill] = tone(ev.color);
      ops.push(T(440, y + 20 + k * 44, ev.time, { s: 27, it: true, c: "#333333", w: 110 }));
      ops.push({ k: "r", x: 560, y: y + 22 + k * 44, w: 320, h: 38, fill, lw: 7, lc: edge });
      ops.push(T(578, y + 20 + k * 44, ev.t, { s: 29, wt: 600, w: 296, h: 40 }));
    });
    if (d.items.length > 4) ops.push(T(578, y + 196 - 30, `and ${d.items.length - 4} more`, { s: 22, it: true, c: "#555555" }));
    for (let k = 0; k < 3; k++) ops.push(HAIR(930, y + 62 + k * 56, R - 930));
    ops.push(i < 6 ? HAIR(L, y + rowh, R - L) : RULE(L, y + rowh, R - L));
  });
  p.spans.forEach((sp, j) => {
    const [edge, fill] = tone(sp.color);
    const x = 318 + j * 56;
    const y0 = top + sp.a * rowh + 10, y1 = top + (sp.b + 1) * rowh - 10;
    ops.push({ k: "r", x, y: y0, w: 46, h: y1 - y0, fill });
    if (!sp.before) ops.push({ k: "r", x, y: y0, w: 46, h: 9, fill: edge });
    ops.push({ k: "vt", x, y: y0 + 24, w: 46, h: y1 - y0 - 34, t: sp.t.toUpperCase() + (sp.after ? "  ·  continues ›" : ""), s: 22, wt: 600, tr: 5 });
  });
  ops.push({ k: "v", x: 905, y: top, h: 7 * rowh, c: "#cccccc", sw: 2 });
  let y = top + 7 * rowh + 40;
  ops.push(LABEL(L, y, "THIS WEEK"));
  for (y += 70; y < 2010; y += 70) ops.push(HAIR(L, y, R - L));
  ops.push(foot(`DAYBOOK · ${p.footer.toUpperCase()}`));
  return ops;
}

export function drawMonth(p, label) {
  const ops = [{ k: "lab", name: label }];
  const weeks = p.rows.map((r) => r.week);
  const mid = [T(L, 262, "WEEKS", { w: 690, al: "right", s: 22, wt: 600, tr: 6, x: 0 })];
  // week numbers, each a link to its week page
  p.rows.forEach((r, i) => mid.push(T(722 + i * 58, 262, r.week, { s: 22, wt: 600, tr: 4, link: r.link })));
  header(ops, String(p.year), p.title, p.corner, [{ text: p.prev, link: null }, mid, { text: p.next, link: null }]);
  const gx = L, gw = 1150, cw = gw / 7, top = 400;
  const rh = Math.floor(1250 / weeks.length);
  ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"].forEach((n, i) => ops.push(LABEL(gx + i * cw + 12, 352, n, { s: 20, tr: 5 })));
  ops.push(LABEL(gx + gw + 30, 352, "THE WEEK", { s: 20, tr: 5 }));
  p.rows.forEach((r, ri) => {
    const y = top + ri * rh;
    ops.push(ri === 0 ? RULE(gx, y, gw + 260) : HAIR(gx, y, gw + 260));
    // bars on up to two tracks
    const tracks = [];
    const shown = [];
    let hidden = 0;
    for (const b of r.bars) {
      let t = tracks.findIndex((end) => end < b.a);
      if (t === -1 && tracks.length < 2) t = tracks.length;
      if (t === -1) { hidden++; continue; }
      tracks[t] = b.b;
      shown.push({ ...b, track: t });
    }
    r.cells.forEach((c, ci) => {
      const x = gx + ci * cw;
      if (c.today) ops.push({ k: "o", x: x + 4, y: y + 6, d: 58, c: CLAY, sw: 3 });
      ops.push(T(c.today ? x + 4 : x + 12, y + 10, c.num, { s: 36, c: c.out ? "#aaaaaa" : "#000000", link: c.link, w: c.today ? 58 : null, al: c.today ? "center" : "left" }));
      const ty = y + 66 + Math.max(tracks.length, 0) * 50 + 8;
      const room = Math.max(0, Math.floor((y + rh - 8 - ty) / 32));
      c.timed.slice(0, room).forEach((ev, j) => {
        const [edge, fill] = tone(ev.color);
        ops.push({ k: "r", x: x + 8, y: ty + j * 32 + 2, w: cw - 16, h: 28, fill, lw: 5, lc: edge });
        ops.push(T(x + 18, ty + j * 32, ev.t, { s: 23, w: cw - 30, h: 30 }));
      });
      // a crowded row (six weeks, two bar tracks) may have no room at all: still say so
      if (c.timed.length > room) ops.push(T(x + cw - 70, y + 14, `+${c.timed.length - room}`, { s: 22, it: true, c: "#555555" }));
      if (ci) ops.push({ k: "v", x, y, h: rh, c: "#cccccc", sw: 1.5 });
    });
    for (const b of shown) {
      const [edge, fill] = tone(b.color);
      const x = gx + b.a * cw + 6, w = (b.b - b.a + 1) * cw - 12;
      const by = y + 66 + b.track * 50;
      ops.push({ k: "r", x, y: by, w, h: 44, fill, lw: 9, lc: edge });
      ops.push(T(x + 22, by + 4, b.t, { s: 24, wt: 600, w: w - 30, h: 38 }));
    }
    // in the week's own column, clear of Sunday's "+N"
    if (hidden) ops.push(T(gx + gw + 30, y + 50, `+${hidden} more all day`, { s: 20, it: true, c: "#555555", w: 230 }));
    ops.push(T(gx + gw + 30, y + 14, `Wk ${r.week}`, { s: 24, it: true, c: "#555555", link: r.link }));
    for (let k = 0; k < 3; k++) ops.push(HAIR(gx + gw + 30, y + 90 + k * 52, 230));
  });
  const gb = top + p.rows.length * rh;
  ops.push(RULE(gx, gb, gw + 260));
  ops.push({ k: "v", x: gx + gw, y: top, h: gb - top, c: "#000000", sw: 2 });
  let y = gb + 50;
  ops.push(LABEL(L, y, "THE MONTH"));
  for (y += 70; y < 2010; y += 70) ops.push(HAIR(L, y, R - L));
  ops.push(foot(`DAYBOOK · ${p.footer.toUpperCase()}`));
  return ops;
}
