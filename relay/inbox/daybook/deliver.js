// Getting a month's book onto the tablet through the reMarkable cloud.
// The first print uploads it; every later print swaps the PDF inside the same
// document and keeps its page list, so your ink stays on its pages (proven by
// scripts/daybook-inktest.mjs on 2026-12-02).
import { randomUUID } from "node:crypto";

const ROOT_LIST = "root";
const enc = (o) => new TextEncoder().encode(typeof o === "string" ? o : JSON.stringify(o));

async function rootEntries(api) {
  const [hash, generation, schemaVersion] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: ROOT_LIST, hash });
  return { entries, generation, schemaVersion };
}

async function readDoc(api, entry) {
  const { entries } = await api.raw.getEntries(entry);
  const text = async (suffix) => {
    const e = entries.find((f) => f.id.endsWith(suffix));
    return e ? JSON.parse(await api.raw.getText(e)) : null;
  };
  return { files: entries, content: await text(".content"), meta: await text(".metadata") };
}

// The book's pages in the document's order, each with its page id and whether
// it carries ink. Pages you added on the tablet (no PDF page) are skipped.
export function pageMap(doc) {
  const inked = new Set(doc.files.filter((f) => f.id.endsWith(".rm")).map((f) => f.id.split("/").pop().replace(/\.rm$/, "")));
  const out = [];
  const c = doc.content || {};
  if (c.cPages && Array.isArray(c.cPages.pages)) {
    for (const p of c.cPages.pages) {
      if (p.deleted !== undefined) continue;
      const i = p.redir ? p.redir.value : -1;
      if (i >= 0) out[i] = { id: p.id, inked: inked.has(p.id) };
    }
  } else if (Array.isArray(c.pages)) {
    c.pages.forEach((id, k) => {
      const i = Array.isArray(c.redirectionPageMap) ? c.redirectionPageMap[k] : k;
      if (i >= 0) out[i] = { id, inked: inked.has(id) };
    });
  }
  return out;
}

// Extend the page list to `total` PDF pages, keeping every existing page id.
export function fitContent(content, total, sizeInBytes) {
  const c = structuredClone(content);
  c.sizeInBytes = String(sizeInBytes);
  if (c.cPages && Array.isArray(c.cPages.pages)) {
    const pages = c.cPages.pages;
    const known = c.cPages.original?.value ?? c.originalPageCount ?? pages.length;
    const last = pages[pages.length - 1];
    const stamp = last?.idx?.timestamp || "1:2";
    let idx = last?.idx?.value || "a";
    for (let i = known; i < total; i++) {
      idx += "n";
      pages.push({ id: randomUUID(), idx: { timestamp: stamp, value: idx }, redir: { timestamp: stamp, value: i } });
    }
    c.cPages.original = { timestamp: c.cPages.original?.timestamp || stamp, value: Math.max(total, known) };
    c.originalPageCount = Math.max(total, known);
    c.pageCount = pages.filter((p) => p.deleted === undefined).length;
  } else {
    const pages = Array.isArray(c.pages) ? c.pages : [];
    const map = Array.isArray(c.redirectionPageMap) ? c.redirectionPageMap : pages.map((_, i) => i);
    for (let i = pages.length; i < total; i++) {
      pages.push(randomUUID());
      map.push(i);
    }
    Object.assign(c, { pages, redirectionPageMap: map, originalPageCount: total, pageCount: pages.length });
  }
  return c;
}

export async function findFolder(api, name) {
  const { entries } = await rootEntries(api);
  for (const e of entries) {
    let m = null;
    try {
      const { entries: files } = await api.raw.getEntries(e);
      const me = files.find((f) => f.id.endsWith(".metadata"));
      if (me) m = JSON.parse(await api.raw.getText(me));
    } catch {
      continue;
    }
    if (m && m.type === "CollectionType" && m.visibleName === name && (m.parent || "") === "" && !m.deleted) return e.id;
  }
  return null;
}

// Where the document stands: missing (never made, or purged), trashed, or live.
export async function lookDoc(api, id) {
  const { entries } = await rootEntries(api);
  const entry = entries.find((e) => e.id === id);
  if (!entry) return { state: "missing" };
  const doc = await readDoc(api, entry);
  if (!doc.meta || doc.meta.deleted || doc.meta.parent === "trash") return { state: "trashed" };
  return { state: "live", entry, doc };
}

export async function swapPdf(api, id, pdf, pageCount) {
  const { entries, generation, schemaVersion } = await rootEntries(api);
  const i = entries.findIndex((e) => e.id === id);
  if (i === -1) throw new Error("book is gone from the cloud");
  const doc = await readDoc(api, entries[i]);
  const content = fitContent(doc.content, pageCount, pdf.length);
  const meta = { ...doc.meta, lastModified: String(Date.now()) };
  const files = [...doc.files];
  const ups = [await api.raw.putFile(`${id}.pdf`, pdf), await api.raw.putFile(`${id}.content`, enc(content)), await api.raw.putFile(`${id}.metadata`, enc(meta))];
  for (const e of ups) {
    await e[Symbol.asyncDispose]();
    const k = files.findIndex((f) => f.id === e.id);
    if (k === -1) files.push(e);
    else files[k] = e;
  }
  const item = await api.raw.putEntries(id, files, schemaVersion);
  await item[Symbol.asyncDispose]();
  entries[i] = item;
  const root = await api.raw.putEntries(ROOT_LIST, entries, 4);
  await root[Symbol.asyncDispose]();
  await api.raw.putRootHash(root.hash, generation, true);
}

export { readDoc };
