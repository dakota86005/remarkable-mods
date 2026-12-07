// Nomad ink test: can Supernote Nomad strokes live on the Paper Pro as real,
// native ink, and be refreshed later without touching what was written on
// the reMarkable?
//
// The page files were made by relay/nomad/note2rm.py from a real Nomad
// notebook. Each page has two layers: "Nomad" (the Nomad's strokes) and
// "Mine" (empty, and the current layer, so new reMarkable ink lands there).
//
//   node nomad-inktest.mjs upload    add "Nomad ink test" (the written lines only)
//   (open it on the tablet, write something on it, close it, let it sync)
//   node nomad-inktest.mjs check     strokes per layer on the page
//   node nomad-inktest.mjs update    as if the Nomad notebook changed: swap in the
//                                    new Nomad layer (adds the drawing), keep the rest
//   node nomad-inktest.mjs cleanup   move the test document to the trash
//
// Needs RM_DEVICE_TOKEN (the relay's /etc/paper-inbox/env). State in $INKTEST_DIR.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const NAME = "Nomad ink test";
const ROOT_LIST = "root";
const DEFAULT_BASE =
  "https://raw.githubusercontent.com/dakota86005/remarkable-mods/claude/project-thread-6ykve8/relay/inbox/scripts/nomad-inktest";
const NOMAD_LAYER = "0:11";

const enc = (s) => new TextEncoder().encode(typeof s === "string" ? s : JSON.stringify(s));
const idKey = (c) => `${c.authorId}:${c.counter}`;

async function fetchBytes(name) {
  const BASE = process.env.NOMAD_FILES || DEFAULT_BASE;
  if (BASE.startsWith("/")) return new Uint8Array(readFileSync(join(BASE, name)));
  const r = await fetch(`${BASE}/${name}`);
  if (!r.ok) throw new Error(`fetch ${name}: ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
}

// ------------------------------------------------------------- the cloud

async function findDoc(api, id) {
  const [rootHash, generation, schemaVersion] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: ROOT_LIST, hash: rootHash });
  const index = entries.findIndex((e) => e.id === id);
  return { entries, index, entry: entries[index], generation, schemaVersion };
}

async function writeRoot(api, entries, generation) {
  const root = await api.raw.putEntries(ROOT_LIST, entries, 4);
  await root[Symbol.asyncDispose]();
  await api.raw.putRootHash(root.hash, generation, true);
}

async function landed(pending) {
  await pending[Symbol.asyncDispose](); // waits for the upload, throws if it failed
  return pending;
}

// ------------------------------------------------------------- the layers

// Layer counts for one parsed page: [{label, id, strokes}]
export function describePage(scene) {
  return scene.layers().map((l) => ({
    label: l.label ?? "", id: idKey(l.id),
    strokes: l.items.filter((i) => i.kind === "line").length,
  }));
}

// New page = the fresh Nomad strokes + everything else from the page as it is
// in the cloud now (other layers, their strokes, text, the current layer).
export function mergePage(current, fresh, RmScene) {
  const isNomadLine = (b) => b.type === "sceneLineItem" && idKey(b.parentId) === NOMAD_LAYER;
  const authors = new Map(current.authors);
  for (const [k, v] of fresh.authors) if (!authors.has(k)) authors.set(k, v);
  const head = [];
  const authorBlock = current.blocks.find((b) => b.type === "authorIds");
  if (authorBlock) head.push({ ...authorBlock, authors });
  const kept = current.blocks.filter((b) => b.type !== "authorIds" && !isNomadLine(b));
  // Nomad lines go right after the layer structure, before the other layers' strokes
  const firstLine = kept.findIndex((b) => b.type === "sceneLineItem" || b.type === "sceneTombstone");
  const at = firstLine === -1 ? kept.length : firstLine;
  const nomadLines = fresh.blocks.filter(isNomadLine);
  return new RmScene([...head, ...kept.slice(0, at), ...nomadLines, ...kept.slice(at)]);
}

// ------------------------------------------------------------------ steps

export async function run(cmd, { api, dir, rm, log = console.log }) {
  mkdirSync(dir, { recursive: true });
  const statePath = join(dir, "state.json");
  let state = {};
  try { state = JSON.parse(readFileSync(statePath, "utf8")); } catch {}
  const save = () => writeFileSync(statePath, JSON.stringify(state, null, 2));
  const doc = JSON.parse(new TextDecoder().decode(await fetchBytes("doc.json")));
  const pageFile = (id) => `${id}/${doc.pageId}.rm`;

  if (cmd === "upload") {
    if (state.id) throw new Error(`already uploaded (${state.id}); run cleanup first`);
    const id = randomUUID();
    const now = String(Date.now());
    const meta = { visibleName: NAME, type: "DocumentType", parent: "", createdTime: now, lastModified: now,
      lastOpened: "0", lastOpenedPage: 0, pinned: false, deleted: false, metadatamodified: false, modified: false,
      synced: true, version: 0 };
    const files = [
      await landed(await api.raw.putFile(`${id}.content`, enc(doc.content))),
      await landed(await api.raw.putFile(`${id}.metadata`, enc(meta))),
      await landed(await api.raw.putFile(pageFile(id), await fetchBytes("v1.rm"))),
    ];
    const found = await findDoc(api, id);
    const entry = await landed(await api.raw.putEntries(id, files, found.schemaVersion));
    await writeRoot(api, [...found.entries, entry], found.generation);
    state.id = id;
    save();
    log(`RESULT: uploaded "${NAME}". On the tablet: sync, open it, write a word or two, close it, let it sync, then run check.`);
    return;
  }

  if (!state.id) throw new Error("no test document yet: run upload first");
  const found = await findDoc(api, state.id);
  if (!found.entry) throw new Error("the test document is gone from the cloud");
  const { entries: files } = await api.raw.getEntries(found.entry);
  const pageEntry = files.find((e) => e.id === pageFile(state.id));
  const current = rm.parseRm(await api.raw.getHash(pageEntry));

  if (cmd === "check") {
    const layers = describePage(current);
    log(JSON.stringify({ layers, authors: current.authors.size }, null, 2));
    const mine = layers.filter((l) => l.id !== NOMAD_LAYER).reduce((n, l) => n + l.strokes, 0);
    log(`RESULT: Nomad layer ${layers.find((l) => l.id === NOMAD_LAYER)?.strokes ?? 0} strokes; reMarkable ink on other layers ${mine} strokes.`);
    return;
  }

  if (cmd === "update") {
    const before = describePage(current);
    const fresh = rm.parseRm(await fetchBytes("v2.rm"));
    const merged = mergePage(current, fresh, rm.RmScene);
    const bytes = rm.serializeRmScene(merged);
    const check = describePage(rm.parseRm(bytes));
    const newPage = await landed(await api.raw.putFile(pageFile(state.id), bytes));
    const newFiles = files.map((f) => (f.id === newPage.id ? newPage : f));
    const entry = await landed(await api.raw.putEntries(state.id, newFiles, found.schemaVersion));
    found.entries[found.index] = entry;
    await writeRoot(api, found.entries, found.generation);
    log(JSON.stringify({ before, after: check }, null, 2));
    log("RESULT: swapped in the new Nomad layer. On the tablet: sync and open it; the drawing should appear and your own ink should still be there.");
    return;
  }

  if (cmd === "cleanup") {
    await api.delete({ id: state.id, hash: found.entry.hash }, true);
    delete state.id;
    save();
    log("RESULT: moved the test document to the trash.");
    return;
  }
  throw new Error(`unknown step ${cmd}`);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const lib = process.env.RMAPI_JS || "rmapi-js";
  const { remarkable } = await import(lib);
  const rm = await import(lib.replace(/index\.js$/, "rm6.js").replace(/^rmapi-js$/, "rmapi-js/dist/rm6.js"));
  const raw = await import(lib.replace(/index\.js$/, "raw.js").replace(/^rmapi-js$/, "rmapi-js/dist/raw.js"));
  const api = await remarkable(process.env.RM_DEVICE_TOKEN);
  await run(process.argv[2], { api, dir: process.env.INKTEST_DIR || "./nomad-inktest", rm: { ...rm, parseRm: raw.parseRm } });
}
