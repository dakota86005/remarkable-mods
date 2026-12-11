// Paper Nomad: .note reading, conversion, Supernote Cloud client, and the sync
// pass against rmapi-js 15's in-memory reMarkable cloud. The notebooks here
// are synthetic: built by makeNote() in the Nomad's file layout.
import { test } from "node:test";
import assert from "node:assert/strict";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { remarkable } from "rmapi-js";
import * as rm6 from "../node_modules/rmapi-js/dist/rm6.js";
import { parseRm } from "../node_modules/rmapi-js/dist/raw.js";
import { parseNote, pageText } from "../nomad/note.js";
import { parseTotalpath, applyErasers } from "../nomad/strokes.js";
import { convertNote, uuid5 } from "../nomad/convert.js";
import { idKey, placement } from "../nomad/page.js";
const back = (p) => { const { k, dx, dy } = placement(NOMAD); return [(p.x - dx) / k, (p.y - dy) / k]; }; // rM point -> Nomad px
import { decodeRle } from "../nomad/bitmap.js";
import { mergeToc, parseToc, serializeToc, TOC_HEADER } from "../nomad/toc.js";
import { supernote, listNotes, hashPassword } from "../nomad/supernote.js";
import { emptyState, nextIdx, syncOnce, applyTags } from "../nomad/sync.js";

const rm = { ...rm6, parseRm };
const NOMAD = { w: 1404, h: 1872, gridW: 11864, gridH: 15819 };

// ------------------------------------------------------- synthetic notebooks

const u32 = (n) => { const b = Buffer.alloc(4); b.writeUInt32LE(n); return b; };

// one stroke record; pts in Nomad page px
function strokeRecord({ pen = 10, color = 0, thickness = 500, pts, boxes = 0, kind = "others", lasso = false }) {
  const head = Buffer.alloc(48);
  [pen, color, thickness, 10, 0, 32].forEach((v, i) => head.writeUInt32LE(v, 4 * i));
  head.writeInt32LE(lasso ? -5 : pen === 3 ? -2 : 5000, 40);
  const str52 = (s) => { const b = Buffer.alloc(52); b.write(s, "ascii"); return b; };
  const pos = Buffer.alloc(8 * pts.length);
  pts.forEach(([x, y], i) => {
    pos.writeInt32LE(Math.round((y * NOMAD.gridH) / NOMAD.h), 8 * i);
    pos.writeInt32LE(Math.round(NOMAD.gridW - (x * NOMAD.gridW) / NOMAD.w), 8 * i + 4);
  });
  const press = Buffer.alloc(2 * pts.length);
  pts.forEach((_, i) => press.writeUInt16LE(500, 2 * i));
  const tilt = Buffer.alloc(4 * pts.length);
  const flags = Buffer.alloc(pts.length, 1);
  return Buffer.concat([head, str52(kind), Buffer.alloc(16), str52(pen === 0 ? "name is not set" : "superNoteNote"), Buffer.alloc(20), u32(boxes), Buffer.alloc(24 * boxes, 7),
    u32(pts.length), pos, u32(pts.length), press, u32(pts.length), tilt, u32(pts.length), flags, Buffer.alloc(40)]);
}

function totalpath(strokes) {
  const recs = strokes.map(strokeRecord);
  return Buffer.concat([u32(recs.length), ...recs.flatMap((r) => [u32(r.length), r])]);
}

// RATTA_RLE picture of a Nomad page: `ink` = rects [x0, y0, x1, y1] drawn black
function rlePicture(ink) {
  const { w, h } = NOMAD;
  const px = new Uint8Array(w * h).fill(0x62);
  for (const [x0, y0, x1, y1] of ink) for (let y = y0; y < y1; y++) px.fill(0x61, y * w + x0, y * w + x1);
  const out = [];
  for (let i = 0; i < px.length;) {
    let n = 1;
    while (i + n < px.length && px[i + n] === px[i] && n < 128) n++;
    out.push(px[i], n - 1);
    i += n;
  }
  return Buffer.from(out);
}

// pages: [{ id, strokes, text, ink }] (ink: rects for the page picture)
export function makeNote(pages, { fileId = "F2026TEST", equipment = "N6" } = {}) {
  const parts = [Buffer.from("noteSN_FILE_VER_20260016")];
  let at = parts[0].length;
  const put = (buf) => { const addr = at; const b = Buffer.concat([u32(buf.length), buf]); parts.push(b); at += b.length; return addr; };
  const header = put(Buffer.from(`<FILE_TYPE:NOTE><APPLY_EQUIPMENT:${equipment}><FILE_ID:${fileId}>`));
  const pageAddrs = pages.map((p) => {
    const tp = put(totalpath(p.strokes));
    let rt = 0;
    const els = [];
    if (p.text) els.push({ type: "Text", label: p.text });
    const pxPerMm = NOMAD.w / (NOMAD.gridW / 100);
    for (const t of p.titles || []) { // one recognised word per heading, centred in its box (mm)
      const [x, y, w, h] = t.rect;
      els.push({ type: "Text", label: t.text, words: [{ label: t.text, "bounding-box": { x: (x + w / 4) / pxPerMm, y: (y + h / 4) / pxPerMm, width: w / 2 / pxPerMm, height: h / 2 / pxPerMm } }] });
    }
    if (els.length) rt = put(Buffer.from(Buffer.from(JSON.stringify({ elements: els })).toString("base64")));
    let layer = "";
    if (p.ink) {
      const bmp = put(rlePicture(p.ink));
      const main = put(Buffer.from(`<LAYERTYPE:NOTE><LAYERPROTOCOL:RATTA_RLE><LAYERNAME:MAINLAYER><LAYERBITMAP:${bmp}>`));
      layer = `<LAYERSEQ:MAINLAYER,BGLAYER><MAINLAYER:${main}><ORIENTATION:1000>`;
    }
    return put(Buffer.from(`<PAGEID:${p.id}><TOTALPATH:${tp}>${rt ? `<RECOGNTEXT:${rt}>` : ""}${layer}`));
  });
  const titles = pages.flatMap((p, i) => (p.titles || []).map((t) => {
    const [x, y, w, h] = t.rect;
    const addr = put(Buffer.from(`<TITLELEVEL:${t.level || 1}><TITLERECT:${x},${y},${w},${h}><TITLESTYLE:1157254>`));
    return `<TITLE_${String(i + 1).padStart(4, "0")}${String(y).padStart(4, "0")}${String(x).padStart(4, "0")}:${addr}>`;
  }));
  const keywords = pages.flatMap((p, i) => (p.keywords || []).map((kw, j) => {
    const addr = put(Buffer.from(`<KEYWORDPAGE:${i + 1}><KEYWORDSEQNO:0><KEYWORDRECT:10,${100 + j},50,50><KEYWORDLEN:${kw.length}><KEYWORD:${kw}>`));
    return `<KEYWORD_${String(i + 1).padStart(4, "0")}${String(100 + j).padStart(4, "0")}:${addr}>`;
  }));
  const footer = put(Buffer.from(pageAddrs.map((a, i) => `<PAGE${i + 1}:${a}>`).join("") + titles.join("") + keywords.join("") + `<FILE_FEATURE:${header}>`));
  parts.push(Buffer.from("tail"), u32(footer));
  return new Uint8Array(Buffer.concat(parts));
}

const line = (x0, y0, x1, y1, n = 6) => Array.from({ length: n }, (_, i) => [x0 + ((x1 - x0) * i) / (n - 1), y0 + ((y1 - y0) * i) / (n - 1)]);

// ------------------------------------------------------------ file reading

test("reads pages, strokes and recognised text from a .note", () => {
  const note = parseNote(makeNote([
    { id: "P1", strokes: [{ pts: line(100, 200, 300, 200) }], text: "hello nomad" },
    { id: "P2", strokes: [] },
  ]));
  assert.equal(note.equipment, "N6");
  assert.deepEqual(note.pages.map((p) => p.pageId), ["P1", "P2"]);
  assert.equal(pageText(note.pages[0]), "hello nomad");
  const s = parseTotalpath(note.pages[0].totalpath, note.device);
  assert.equal(s.length, 1);
  assert.equal(s[0].pen, 10);
  assert.equal(s[0].thickness, 500);
  assert.ok(Math.abs(s[0].points[0][0] - 100) < 0.2 && Math.abs(s[0].points[0][1] - 200) < 0.2, String(s[0].points[0]));
  assert.ok(Math.abs(s[0].points.at(-1)[0] - 300) < 0.2);
});

test("a stroke in an unknown layout is skipped, not fatal", () => {
  const tp = Buffer.from(totalpath([{ pts: line(1, 1, 9, 9) }, { pts: line(20, 20, 40, 40) }, { pts: line(50, 50, 60, 60) }]));
  // break the middle stroke: claim more points than its record holds
  const first = tp.readUInt32LE(4);
  const second = 4 + 4 + first;
  const rec = tp.subarray(second + 4, second + 4 + tp.readUInt32LE(second));
  rec.writeUInt32LE(99999, rec.indexOf("superNoteNote") + 52 + 24);
  const s = parseTotalpath(new Uint8Array(tp), NOMAD);
  assert.equal(s.length, 2);
  assert.equal(s.skipped, 1);
  assert.ok(Math.abs(s[1].points[0][0] - 50) < 0.2);
});

test("strokes that carry boxes before their points are read too", () => {
  const tp = Buffer.from(totalpath([{ pts: line(1, 1, 9, 9) }, { pts: line(20, 20, 40, 40), boxes: 5 }, { color: 255, pen: 3, pts: line(70, 70, 80, 80), boxes: 4 }]));
  const s = parseTotalpath(new Uint8Array(tp), NOMAD);
  assert.equal(s.skipped, 0);
  assert.equal(s.length, 3);
  assert.ok(Math.abs(s[1].points[0][0] - 20) < 0.2 && Math.abs(s[1].points.at(-1)[1] - 40) < 0.2);
  assert.equal(s[2].color, 255);
});

test("lasso paths are never drawn", () => {
  const c = convertNote(makeNote([{ id: "P1", strokes: [{ pts: line(10, 10, 90, 90) }, { pen: 4, thickness: 200, lasso: true, pts: line(0, 0, 400, 400, 30) }] }]), rm);
  assert.equal(c.pages[0].strokes, 1);
});

test("a title highlight becomes gray shading under the writing", () => {
  const c = convertNote(makeNote([{ id: "P1", strokes: [
    { pts: line(110, 130, 400, 130) },
    { pen: 0, thickness: 2000, kind: "0001", pts: [[100, 100], [500, 180]] },
  ] }]), rm);
  const strokes = parseRm(c.pages[0].rm).strokes();
  const gray = strokes.filter((s) => s.color === 1), black = strokes.filter((s) => s.color === 0);
  assert.ok(gray.length >= 3, `gray rows: ${gray.length}`);
  assert.equal(black.length, 1);
  assert.ok(strokes.indexOf(black[0]) > strokes.indexOf(gray.at(-1)), "writing drawn after the shading");
  const ys = gray.flatMap((s) => s.points.map((p) => back(p)[1]));
  assert.ok(Math.min(...ys) >= 100 && Math.max(...ys) <= 180);
});

test("the Nomad's own page picture drops ink it no longer shows", () => {
  const c = convertNote(makeNote([{ id: "P1", ink: [[90, 90, 310, 110]], strokes: [
    { pts: line(100, 100, 300, 100, 21) }, // shown
    { pts: line(100, 500, 300, 500, 21) }, // lasso-deleted: gone from the picture
    { pts: line(100, 100, 100, 700, 61) }, // only its top still shown
  ] }]), rm);
  const strokes = parseRm(c.pages[0].rm).strokes();
  assert.equal(strokes.length, 2);
  assert.ok(strokes[1].points.every((p) => back(p)[1] <= 115), "only the part inside the picture is kept");
  const blank = convertNote(makeNote([{ id: "P1", ink: [], strokes: [{ pts: line(100, 100, 300, 100) }] }]), rm);
  assert.equal(blank.pages[0].strokes, 0);
});

test("RLE pictures decode, long and held runs included", () => {
  // 0xff = 0x4000 ink; a held run (top bit) joined with the next pair of the
  // same colour = 1 + 9 + 256 background; a held run followed by another
  // colour stands alone = 256 ink; then 2 background.
  const held = 0x80 | 1; // ((1) + 1) << 7 = 256
  const data = [0x61, 0xff, 0x62, held, 0x62, 9, 0x61, held, 0x62, 1];
  const w = 0x4000 + 266 + 256 + 2;
  const m = decodeRle(new Uint8Array(data), w, 1);
  assert.ok(m);
  assert.equal(m.slice(0, 0x4000).every((v) => v === 1), true);
  assert.equal(m.slice(0x4000, 0x4000 + 266).every((v) => v === 0), true);
  assert.equal(m.slice(0x4000 + 266, 0x4000 + 266 + 256).every((v) => v === 1), true);
  assert.equal(decodeRle(new Uint8Array(data), w + 5, 1), null, "wrong size is refused");
});

test("Nomad headings are read with their recognised names", () => {
  const c = convertNote(makeNote([
    { id: "P1", strokes: [], titles: [{ rect: [300, 900, 500, 80], text: "Second", level: 2 }, { rect: [300, 100, 500, 80], text: "First" }] },
    { id: "P2", strokes: [], titles: [{ rect: [100, 100, 400, 80] }] },
  ]), rm);
  assert.deepEqual(c.headings.map((h) => [h.name, h.level, h.pageId === c.pages[0].id]), [
    ["First", 0, true], ["Second", 1, true], ["Heading, page 2", 0, false],
  ]);
});

test("headings merge into betterToc's toc.rm without touching entries made on the reMarkable", () => {
  const pages = ["pa", "pb", "pc"];
  const h = (pageId, name, y) => ({ pageId, name, level: 0, rect: [0, y, 10, 10] });
  const mine = { "toc:abc": { name: "My own", level: 0, targetPageId: "pb", afterEntry: null }, _numberStyle: "arabic" };
  const t1 = mergeToc(mine, [h("pa", "A", 5), h("pc", "C", 5)], pages);
  const order = (t) => { const out = []; let k = Object.keys(t).find((q) => !q.startsWith("_") && t[q].afterEntry === null); while (k) { out.push(t[k].name); const cur = k; k = Object.keys(t).find((q) => !q.startsWith("_") && t[q].afterEntry === cur); } return out; };
  assert.deepEqual(order(t1), ["A", "My own", "C"]);
  assert.equal(t1._numberStyle, "arabic");
  assert.equal(mergeToc(t1, [h("pa", "A", 5), h("pc", "C", 5)], pages), null, "no change, nothing to write");
  // renamed in betterToc: kept. Gone from the Nomad: dropped. New: slotted in by page.
  const key = Object.keys(t1).find((k) => t1[k].name === "A");
  const renamed = { ...t1, [key]: { ...t1[key], name: "A (mine)" } };
  const t2 = mergeToc(renamed, [h("pa", "A", 5), h("pb", "B", 5)], pages);
  assert.deepEqual(order(t2), ["A (mine)", "My own", "B"]);
  // the file: fixed header, then JSON
  const bytes = serializeToc(t2);
  assert.equal(new TextDecoder().decode(bytes.subarray(0, 43)), TOC_HEADER);
  assert.equal(TOC_HEADER.length, 43);
  assert.deepEqual(parseToc(bytes), t2);
});

test("Nomad keywords become page tags; tags made on the reMarkable stay", () => {
  const c = convertNote(makeNote([{ id: "P1", strokes: [], keywords: ["cardiology", "cardiology"] }, { id: "P2", strokes: [], keywords: ["Critical care"] }]), rm);
  assert.deepEqual(c.tags, [{ pageId: c.pages[0].id, name: "cardiology" }, { pageId: c.pages[1].id, name: "Critical care" }]);
  const content = { pageTags: [{ name: "mine", pageId: c.pages[0].id, timestamp: 1 }] };
  const a = applyTags(content, c.tags, [], 5);
  assert.equal(a.changed, true);
  assert.deepEqual(content.pageTags.map((t) => t.name), ["mine", "cardiology", "Critical care"]);
  assert.equal(applyTags(content, c.tags, a.ours, 6).changed, false);
  // keyword removed on the Nomad: our tag goes, the reMarkable's stays
  const b = applyTags(content, c.tags.slice(1), a.ours, 7);
  assert.equal(b.changed, true);
  assert.deepEqual(content.pageTags.map((t) => t.name), ["mine", "Critical care"]);
  assert.deepEqual(b.ours, [`${c.pages[1].id}|Critical care`]);
});

test("rejects files that aren't notebooks", () => {
  assert.throws(() => parseNote(new TextEncoder().encode("%PDF-1.7 nope nope nope nope")), /not a Supernote/);
});

test("eraser strokes cut the ink drawn before them, not after", () => {
  const strokes = [
    { color: 0, points: line(0, 100, 200, 100, 21), pressure: Array(21).fill(500) },
    { color: 255, points: line(100, 50, 100, 150, 5), pressure: Array(5).fill(500) },
    { color: 0, points: line(100, 60, 100, 140, 5), pressure: Array(5).fill(500) },
  ];
  const ink = applyErasers(strokes, 9);
  assert.equal(ink.length, 3); // the horizontal line split in two, the later stroke kept
  assert.ok(ink.slice(0, 2).every((s) => s.points.every(([x]) => Math.abs(x - 100) > 9)));
  assert.deepEqual(ink[2].points, strokes[2].points);
});

test("converts to a two-layer reMarkable page with stable ids", () => {
  const bytes = makeNote([{ id: "P1", strokes: [{ pts: line(0, 0, 1404, 1872) }] }]);
  const a = convertNote(bytes, rm), b = convertNote(bytes, rm);
  assert.equal(a.pages[0].id, uuid5("nomad:F2026TEST:P1"));
  assert.equal(a.pages[0].sig, b.pages[0].sig);
  const scene = parseRm(a.pages[0].rm);
  assert.deepEqual(scene.layers().map((l) => [l.label, l.items.length]), [["Nomad", 1], ["Mine", 0]]);
  assert.deepEqual(scene.paperSize, [1620, 2160]);
  const pts = scene.strokes()[0].points;
  // 1.25x real size (Nomad 300 ppi, Paper Pro 229 ppi), centred on the page
  const w = 1404 * (1.25 * 229 / 25.4) / (1404 / 118.64), h = 1872 * (1.25 * 229 / 25.4) / (1404 / 118.64);
  assert.ok(Math.abs(pts[0].x + w / 2) < 0.5 && Math.abs(pts[0].y - (2160 - h) / 2) < 0.5, `${pts[0].x},${pts[0].y}`); // top left
  assert.ok(Math.abs(pts.at(-1).x - w / 2) < 0.5 && Math.abs(pts.at(-1).y - (2160 + h) / 2) < 0.5); // bottom right
  assert.ok(w > 1300 && w < 1360, String(w));
});

test("uuid5 matches Python's uuid.uuid5(NAMESPACE_URL, ...)", () => {
  assert.equal(uuid5("nomad:F:P"), "f21e638d-9ace-59ae-8e5a-8c5c6ef15353");
});

test("skips notebooks from other Supernote models", () => {
  const c = convertNote(makeNote([{ id: "P1", strokes: [] }], { equipment: "N5" }), rm);
  assert.equal(c.supported, false);
});

test("page order keys always sort after the last", () => {
  let k = "";
  const seen = [];
  for (let i = 0; i < 60; i++) { k = nextIdx(k); seen.push(k); }
  assert.deepEqual([...seen].sort(), seen);
  assert.ok(nextIdx("ab") > "ab" && nextIdx("bz") > "bz");
});

// ------------------------------------------------------- Supernote Cloud

function fakeSupernote({ files, password = "pw" }) {
  const calls = [];
  let issued = 0;
  const tokens = new Set();
  const f = async (url, init = {}) => {
    const u = new URL(url);
    calls.push(u.pathname);
    const json = (o, status = 200, headers = {}) => new Response(JSON.stringify(o), { status, headers });
    if (u.pathname === "/api/csrf") return new Response("", { headers: { "X-XSRF-TOKEN": "x1", "Set-Cookie": "SESSION=s1; Path=/" } });
    if (u.hostname === "oss.example") return new Response(files.find((x) => x.id === u.pathname.slice(1)).bytes);
    assert.equal(init.headers["X-XSRF-TOKEN"], "x1");
    assert.match(init.headers.Cookie, /SESSION=s1/);
    // read ids from the raw text: Supernote ids are 19-digit numbers
    const raw = init.body || "{}";
    const body = JSON.parse(raw.replace(/(:\s*)(-?\d{16,})/g, '$1"$2"'));
    if (u.pathname === "/api/user/query/token") return json({ success: true });
    if (u.pathname === "/api/official/user/query/random/code") return json({ success: true, randomCode: "rc", timestamp: "t1" });
    if (u.pathname === "/api/official/user/account/login/new") {
      if (body.password !== hashPassword(password, "rc")) return json({ success: false, errorCode: "E0019", errorMsg: "wrong password" });
      const t = `tok${++issued}`; tokens.add(t); return json({ success: true, token: t });
    }
    if (!tokens.has(init.headers["x-access-token"])) return json({ success: false, errorCode: "E0712", errorMsg: "login expired" });
    if (u.pathname === "/api/file/list/query") {
      const list = files.filter((x) => x.dir === String(body.directoryId));
      assert.match(raw, /"directoryId":\d+[,}]/); // a bare number, as the web page sends it
      const rows = list.map((x) => `{"id":${x.id},"directoryId":"${x.dir}","fileName":${JSON.stringify(x.name)},"md5":"${x.md5 || ""}","isFolder":"${x.folder ? "Y" : "N"}"}`);
      return new Response(`{"success":true,"pages":1,"userFileVOList":[${rows.join(",")}]}`);
    }
    if (u.pathname === "/api/file/download/url") return json({ success: true, url: `https://oss.example/${body.id}`, md5: "" });
    return json({ success: false, errorMsg: "unknown " + u.pathname });
  };
  return { f, calls, expire: () => tokens.clear() };
}

test("Supernote Cloud: login, list the Note folder tree, download", async () => {
  const note = makeNote([{ id: "P1", strokes: [] }]);
  const files = [
    { id: "1325747201225261057", dir: "0", name: "Note", folder: true }, { id: "1325747201158152193", dir: "0", name: "Document", folder: true },
    { id: "1325747201296564224", dir: "1325747201225261057", name: "Work", folder: true },
    { id: "1325747201317535745", dir: "1325747201225261057", name: "Daily.note", md5: "a", bytes: note },
    { id: "1325747201271398401", dir: "1325747201296564224", name: "Rounds.note", md5: "b", bytes: note },
    { id: "1325747201250426880", dir: "1325747201296564224", name: "scan.pdf", md5: "c" },
  ];
  const fake = fakeSupernote({ files });
  const sn = supernote({ fetch: fake.f });
  await assert.rejects(sn.login("me@example.com", "nope"), /wrong password/);
  await sn.login("me@example.com", "pw");
  const notes = await listNotes(sn);
  assert.deepEqual(notes.map((n) => [n.title, n.path.join("/")]).sort(), [["Daily", ""], ["Rounds", "Work"]]);
  const { bytes } = await sn.download("1325747201317535745");
  assert.equal(parseNote(bytes).pages.length, 1);
  fake.expire();
  await assert.rejects(sn.list(0), (e) => e.auth === true);
});

// ------------------------------------------------------- the sync pass

function rmWorld() {
  const cloud = new FakeCloud();
  const hosts = testHosts();
  const REAL = {
    "https://webapp-prod.cloud.remarkable.engineering": hosts.authHost,
    "https://eu.tectonic.remarkable.com": hosts.rawHost,
    "https://internal.cloud.remarkable.com": hosts.uploadHost,
  };
  globalThis.fetch = async (url, init) => {
    url = String(url);
    for (const [r, t] of Object.entries(REAL)) if (url.startsWith(r)) url = t + url.slice(r.length);
    return cloud.fetch(url, init);
  };
  return cloud;
}

async function rootItems(api) {
  const [hash] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash });
  const out = [];
  for (const e of entries) {
    const { entries: files } = await api.raw.getEntries(e);
    const meta = JSON.parse(await api.raw.getText(files.find((f) => f.id.endsWith(".metadata"))));
    out.push({ id: e.id, entry: e, files, meta });
  }
  return out;
}

// the tablet writes one stroke on the Mine layer of a page
async function tabletWrites(api, docId, pageId) {
  const [root, gen, schema] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const i = entries.findIndex((e) => e.id === docId);
  const { entries: files } = await api.raw.getEntries(entries[i]);
  const k = files.findIndex((f) => f.id === `${docId}/${pageId}.rm`);
  const scene = parseRm(await api.raw.getHash(files[k]));
  const nomadLine = scene.blocks.find((b) => b.type === "sceneLineItem");
  const mine = { ...nomadLine, parentId: { authorId: 0, counter: 14 },
    item: { ...nomadLine.item, itemId: { authorId: 2, counter: 7 }, leftId: { authorId: 0, counter: 0 } } };
  const blocks = scene.blocks.map((b) => (b.type === "authorIds" ? { ...b, authors: new Map([...b.authors, [2, "11111111-2222-4333-8444-555555555555"]]) } : b));
  const e = await api.raw.putFile(files[k].id, rm6.serializeRmScene(new rm6.RmScene([...blocks, mine])));
  await e[Symbol.asyncDispose]();
  files[k] = e;
  const doc = await api.raw.putEntries(docId, files, schema);
  await doc[Symbol.asyncDispose]();
  entries[i] = doc;
  const r = await api.raw.putEntries("root", entries, 4);
  await r[Symbol.asyncDispose]();
  await api.raw.putRootHash(r.hash, gen);
}

async function pageLayers(api, docId, pageId) {
  const it = (await rootItems(api)).find((x) => x.id === docId);
  const f = it.files.find((x) => x.id === `${docId}/${pageId}.rm`);
  return Object.fromEntries(parseRm(await api.raw.getHash(f)).layers().map((l) => [l.label, l.items.length]));
}

test("sync: adds notebooks into Nomad/, updates only the Nomad layer, adds pages, leaves trash alone", async () => {
  const cloud = rmWorld();
  const api = await remarkable(cloud.deviceToken);
  const files = [
    { id: "1325747201225261057", dir: "0", name: "Note", folder: true },
    { id: "1325747201296564224", dir: "1325747201225261057", name: "Work", folder: true },
    { id: "1325747201317535745", dir: "1325747201225261057", name: "Daily.note", md5: "a1", bytes: makeNote([{ id: "P1", strokes: [{ pts: line(10, 10, 50, 50) }], text: "day one", titles: [{ rect: [100, 100, 300, 80], text: "Rounds" }], keywords: ["cardiology"] }], { fileId: "FD" }) },
    { id: "1325747201271398401", dir: "1325747201296564224", name: "Rounds.note", md5: "b1", bytes: makeNote([{ id: "P1", strokes: [] }], { fileId: "FR" }) },
  ];
  const fake = fakeSupernote({ files });
  const sn = supernote({ fetch: (u, i) => (String(u).startsWith("https://cloud.supernote.com") || String(u).startsWith("https://oss.example") ? fake.f(u, i) : globalThis.fetch(u, i)) });
  await sn.login("me@example.com", "pw");
  const state = emptyState();
  const logs = [];
  const texts = [];
  const r1 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s), saveText: (n, c) => texts.push([n.title, c.pages[0].text]) });
  assert.equal(r1.changed, 2);
  assert.deepEqual(texts.find((t) => t[0] === "Daily"), ["Daily", "day one\nRounds"]);

  let items = await rootItems(api);
  const byName = (n) => items.find((x) => x.meta.visibleName === n);
  const nomad = byName("Nomad"), work = byName("Work");
  assert.equal(nomad.meta.type, "CollectionType");
  assert.equal(nomad.meta.parent, "");
  assert.equal(work.meta.parent, nomad.id);
  assert.equal(byName("Daily").meta.parent, nomad.id);
  assert.equal(byName("Rounds").meta.parent, work.id);
  const tocFile = byName("Daily").files.find((f) => f.id.endsWith("/toc.rm"));
  const toc1 = parseToc(await api.raw.getHash(tocFile));
  assert.deepEqual(Object.values(toc1).map((e) => [e.name, e.targetPageId]), [["Rounds", uuid5("nomad:FD:P1")]]);
  assert.ok(!byName("Rounds").files.some((f) => f.id.endsWith("/toc.rm")), "no headings, no toc.rm");
  const dc = JSON.parse(await api.raw.getText(byName("Daily").files.find((f) => f.id.endsWith(".content"))));
  assert.deepEqual(dc.pageTags.map((t) => [t.name, t.pageId]), [["cardiology", uuid5("nomad:FD:P1")]]);

  // nothing changed: nothing written
  const r2 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r2.changed, 0);
  // a notebook drawn by an older converter is redrawn once, though its file didn't change
  state.notes["1325747201271398401"].converter = 1;
  state.notes["1325747201271398401"].sigs = {};
  const r2b = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r2b.checked, 1);
  assert.equal(r2b.changed, 1);
  assert.equal((await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) })).changed, 0);

  // write on the reMarkable, then the Nomad notebook grows: a stroke on page 1, a new page 2
  const daily = state.notes["1325747201317535745"].rmId;
  const p1 = uuid5("nomad:FD:P1"), p2 = uuid5("nomad:FD:P2");
  await tabletWrites(api, daily, p1);
  files[2].md5 = "a2";
  files[2].bytes = makeNote([
    { id: "P1", strokes: [{ pts: line(10, 10, 50, 50) }, { pts: line(60, 60, 90, 90) }] },
    { id: "P2", strokes: [{ pts: line(5, 5, 9, 9) }] },
  ], { fileId: "FD" });
  const r3 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r3.changed, 1);
  assert.deepEqual(await pageLayers(api, daily, p1), { Nomad: 2, Mine: 1 });
  assert.deepEqual(await pageLayers(api, daily, p2), { Nomad: 1, Mine: 0 });
  items = await rootItems(api);
  const d = items.find((x) => x.id === daily);
  const content = JSON.parse(await api.raw.getText(d.files.find((f) => f.id.endsWith(".content"))));
  assert.deepEqual(content.cPages.pages.map((p) => p.id), [p1, p2]);
  assert.equal(content.pageCount, 2);
  // the heading went into betterToc's file; the second version dropped it
  assert.ok(logs.some((l) => /updated Daily: .*headings/.test(l)));
  const toc = parseToc(await api.raw.getHash(d.files.find((f) => f.id === `${daily}/toc.rm`)));
  assert.deepEqual(toc, {});

  // moved to the reMarkable trash: left alone from then on
  const [rh, gen, schema] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: rh });
  const i = entries.findIndex((e) => e.id === daily);
  const { entries: df } = await api.raw.getEntries(entries[i]);
  const mi = df.findIndex((f) => f.id.endsWith(".metadata"));
  const meta = JSON.parse(await api.raw.getText(df[mi]));
  const me = await api.raw.putFile(df[mi].id, new TextEncoder().encode(JSON.stringify({ ...meta, parent: "trash" })));
  await me[Symbol.asyncDispose]();
  df[mi] = me;
  const de = await api.raw.putEntries(daily, df, schema); await de[Symbol.asyncDispose]();
  entries[i] = de;
  const re = await api.raw.putEntries("root", entries, 4); await re[Symbol.asyncDispose]();
  await api.raw.putRootHash(re.hash, gen);
  files[2].md5 = "a3";
  const r4 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r4.changed, 0);
  assert.equal(state.notes["1325747201317535745"].trashed, true);
  assert.ok(logs.some((l) => /reMarkable trash/.test(l)));

  // a notebook that can't be read is logged and skipped; the others still come through
  files.push({ id: "1325747201317535999", dir: "1325747201225261057", name: "Broken.note", md5: "x1", bytes: new Uint8Array([1, 2, 3]) });
  files.push({ id: "1325747201317536000", dir: "1325747201225261057", name: "Later.note", md5: "y1", bytes: makeNote([{ id: "P1", strokes: [] }], { fileId: "FL" }) });
  const r5 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r5.changed, 1);
  assert.ok(logs.some((l) => /could not read Broken/.test(l)));
  assert.equal(state.notes["1325747201317535999"].failedMd5, "x1");
  assert.ok((await rootItems(api)).some((x) => x.meta.visibleName === "Later"));
  const r6 = await syncOnce({ sn, api, rm, state, log: (s) => logs.push(s) });
  assert.equal(r6.checked ?? 0, 0); // the same broken file isn't fetched again until it changes

  // the saved Supernote login expired: the error says so (main.js logs in again)
  fake.expire();
  await assert.rejects(syncOnce({ sn, api, rm, state, log: () => {} }), (e) => e.auth === true);
});
