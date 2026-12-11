// One pass of Nomad -> reMarkable: find notebooks that changed in Supernote
// Cloud, convert them, and write them into a "Nomad" folder on the reMarkable.
//
// - A new Nomad notebook becomes a new reMarkable notebook (same name, inside
//   "Nomad", with the Nomad's subfolders mirrored).
// - A changed notebook only gets its changed pages rewritten, and on those
//   pages only the "Nomad" layer is replaced: anything written on the
//   reMarkable (the "Mine" layer, or any other layer) stays. New Nomad pages
//   are added at the end.
// - Moves, renames and deletes made on the reMarkable are left alone. A
//   notebook moved to the reMarkable's trash is no longer updated.
// - Nomad keywords become reMarkable page tags. Tags added on the
//   reMarkable are kept; a tag we added goes when its keyword goes.
// - Nomad headings become betterToc entries in <doc>/toc.rm (see toc.js);
//   entries made on the reMarkable are kept.
// - Nothing is ever deleted on either side.
import { randomUUID } from "node:crypto";
import { listNotes } from "./supernote.js";
import { convertNote } from "./convert.js";
import { mergePage, NOMAD_AUTHOR } from "./page.js";
import { parseToc, mergeToc, serializeToc } from "./toc.js";

const ROOT = "root";
const enc = (v) => new TextEncoder().encode(typeof v === "string" ? v : JSON.stringify(v));
const dec = (b) => new TextDecoder().decode(b);

async function landed(pending) {
  await pending[Symbol.asyncDispose]();
  return pending;
}

// page order keys: "ba", "bb", ... "bz", "bza", ... (each after the last)
export function nextIdx(last) {
  if (!last) return "ba";
  const c = last.at(-1);
  return c < "z" ? last.slice(0, -1) + String.fromCharCode(c.charCodeAt(0) + 1) : last + "a";
}

function newContent(pageIds) {
  let idx = "";
  return {
    fileType: "notebook", formatVersion: 2, orientation: "portrait", pageCount: pageIds.length,
    cPages: {
      pages: pageIds.map((id) => {
        idx = nextIdx(idx);
        return { id, idx: { timestamp: "1:2", value: idx }, template: { timestamp: "1:1", value: "Blank" } };
      }),
      original: { timestamp: "0:0", value: -1 },
      lastOpened: { timestamp: "1:1", value: pageIds[0] || "" },
      uuids: [{ first: NOMAD_AUTHOR, second: 1 }],
    },
    customZoomCenterX: 0, customZoomCenterY: 1080, customZoomOrientation: "portrait",
    customZoomPageHeight: 2160, customZoomPageWidth: 1620, customZoomScale: 1, zoomMode: "bestFit",
    extraMetadata: {}, tags: [], pageTags: [], textAlignment: "justify", textScale: 1, lineHeight: -1, margins: 125,
  };
}

function metadata(name, parent, type = "DocumentType") {
  const now = String(Date.now());
  return { visibleName: name, type, parent, createdTime: now, lastModified: now, lastOpened: "0",
    lastOpenedPage: 0, pinned: false, deleted: false, metadatamodified: false, modified: false, synced: true, version: 0 };
}

// Bump when the conversion changes how pages look: every notebook is then
// redrawn once (its Nomad layer only), even if its Nomad file didn't change.
export const CONVERTER = 3; // 3: Nomad keywords as page tags

// Put the Nomad's keywords into .content pageTags. `ours` = "pageId|name"
// keys we added before. -> { changed, ours }
export function applyTags(content, tags, ours = [], now = Date.now()) {
  const list = Array.isArray(content.pageTags) ? [...content.pageTags] : [];
  const key = (t) => `${t.pageId}|${t.name}`;
  const want = new Set(tags.map(key));
  const before = list.length;
  const kept = list.filter((t) => want.has(key(t)) || !ours.includes(key(t)));
  const have = new Set(kept.map(key));
  const added = tags.filter((t) => !have.has(key(t))).map((t) => ({ name: t.name, pageId: t.pageId, timestamp: now }));
  content.pageTags = [...kept, ...added];
  const mine = new Set(ours.filter((k) => want.has(k)));
  for (const t of added) mine.add(key(t));
  return { changed: added.length > 0 || kept.length !== before, ours: [...mine] };
}

export function emptyState() {
  return { notes: {}, folders: {} };
}

export async function syncOnce({ sn, api, rm, state, log = console.log, maxPerRun = 15, saveText }) {
  const all = await listNotes(sn);
  const todo = all.filter((n) => {
    const rec = state.notes[n.id];
    if (rec?.failedMd5 && n.md5 && rec.failedMd5 === n.md5 && (rec.converter || 1) >= CONVERTER) return false; // same file failed before: wait for a change
    return !rec || (!rec.trashed && (!n.md5 || rec.md5 !== n.md5 || (rec.converter || 1) < CONVERTER));
  }).slice(0, maxPerRun);
  if (!todo.length) return { notes: all.length, changed: 0 };

  const [rootHash, generation, schema] = await api.raw.getRootHash();
  const { entries: rootEntries } = await api.raw.getEntries({ id: ROOT, hash: rootHash });
  const byId = new Map(rootEntries.map((e, i) => [e.id, i]));
  const readJson = async (entry, suffix) => {
    const { entries } = await api.raw.getEntries(entry);
    const f = entries.find((e) => e.id.endsWith(suffix));
    return f ? JSON.parse(await api.raw.getText(f)) : null;
  };
  const setEntry = (entry) => {
    if (byId.has(entry.id)) rootEntries[byId.get(entry.id)] = entry;
    else { byId.set(entry.id, rootEntries.length); rootEntries.push(entry); }
  };
  const folders = { ...state.folders };

  async function makeFolder(name, parent) {
    const id = randomUUID();
    const files = [
      await landed(await api.raw.putFile(`${id}.metadata`, enc(metadata(name, parent, "CollectionType")))),
      await landed(await api.raw.putFile(`${id}.content`, enc("{}"))),
    ];
    setEntry(await landed(await api.raw.putEntries(id, files, schema)));
    return id;
  }

  // the reMarkable folder for a Nomad path, made on first use
  async function folderFor(path) {
    let parent = "";
    for (let i = 0; i <= path.length; i++) {
      const key = ["Nomad", ...path.slice(0, i)].join("/");
      let id = folders[key];
      if (id && byId.has(id)) {
        const meta = await readJson(rootEntries[byId.get(id)], ".metadata").catch(() => null);
        if (!meta || meta.deleted || meta.parent === "trash") id = undefined;
      } else id = undefined;
      if (!id) {
        id = await makeFolder(i === 0 ? "Nomad" : path[i - 1], parent);
        folders[key] = id;
        log(`made folder ${key}`);
      }
      parent = id;
    }
    return parent;
  }

  // write the notebook's headings into its toc.rm; true when it changed
  async function writeToc(docId, files, headings, pageOrder) {
    const name = `${docId}/toc.rm`;
    const i = files.findIndex((e) => e.id === name);
    if (i === -1 && !headings.length) return false;
    const current = i === -1 ? {} : parseToc(await api.raw.getHash(files[i]));
    if (current === null) { log(`left alone the headings of ${docId}: its toc.rm isn't readable`); return false; }
    const merged = mergeToc(current, headings, pageOrder);
    if (!merged) return false;
    const fe = await landed(await api.raw.putFile(name, serializeToc(merged)));
    if (i === -1) files.push(fe); else files[i] = fe;
    return true;
  }

  const updates = {};
  let changed = 0;
  for (const n of todo) {
    const rec = state.notes[n.id] ? { ...state.notes[n.id], sigs: { ...state.notes[n.id].sigs } } : { sigs: {} };
    delete rec.failedMd5;
    let conv;
    try {
      const { bytes } = await sn.download(n.id);
      conv = convertNote(bytes, rm);
    } catch (err) {
      if (err.auth) throw err; // the login expired: main.js logs in again
      // one notebook that can't be read mustn't hold up the others
      log(`could not read ${n.title}: ${err.message}`);
      updates[n.id] = { ...rec, failedMd5: n.md5, title: n.title, converter: CONVERTER };
      continue;
    }
    const skipped = conv.pages.reduce((t, p) => t + p.skipped, 0);
    if (skipped) log(`${n.title}: ${skipped} stroke(s) in a layout I can't read yet were left out`);
    if (!conv.supported) {
      log(`skipped ${n.title}: not a Nomad notebook (${conv.note.equipment || "unknown device"})`);
      updates[n.id] = { ...rec, md5: n.md5, title: n.title, unsupported: true, converter: CONVERTER };
      continue;
    }
    if (saveText) saveText(n, conv);

    if (rec.rmId && byId.has(rec.rmId)) {
      const entry = rootEntries[byId.get(rec.rmId)];
      const { entries: files } = await api.raw.getEntries(entry);
      const metaFile = files.find((e) => e.id.endsWith(".metadata"));
      const meta = metaFile ? JSON.parse(await api.raw.getText(metaFile)) : {};
      if (meta.deleted || meta.parent === "trash") {
        log(`left alone ${n.title}: it is in the reMarkable trash`);
        updates[n.id] = { ...rec, md5: n.md5, trashed: true, converter: CONVERTER };
        continue;
      }
      const contentFile = files.find((e) => e.id.endsWith(".content"));
      const content = JSON.parse(await api.raw.getText(contentFile));
      const pages = content.cPages?.pages || [];
      const have = new Set(pages.filter((p) => !p.deleted).map((p) => p.id));
      let contentChanged = false, touched = 0;
      for (const p of conv.pages) {
        if (rec.sigs[p.id] === p.sig && have.has(p.id)) continue;
        const name = `${rec.rmId}/${p.id}.rm`;
        let out = p.rm;
        const existing = files.find((e) => e.id === name);
        if (existing && have.has(p.id)) {
          const current = rm.parseRm(await api.raw.getHash(existing));
          if (current.version === 6) out = rm.serializeRmScene(mergePage(current, rm.parseRm(p.rm), rm.RmScene));
        }
        if (!have.has(p.id)) {
          const last = pages.map((q) => q.idx?.value || "").sort().at(-1);
          pages.push({ id: p.id, idx: { timestamp: "1:2", value: nextIdx(last) }, template: { timestamp: "1:1", value: "Blank" } });
          have.add(p.id);
          contentChanged = true;
        }
        const fe = await landed(await api.raw.putFile(name, out));
        const i = files.findIndex((e) => e.id === name);
        if (i === -1) files.push(fe); else files[i] = fe;
        rec.sigs[p.id] = p.sig;
        touched++;
      }
      const tagged = applyTags(content, conv.tags, rec.tags);
      rec.tags = tagged.ours;
      if (tagged.changed) contentChanged = true;
      if (contentChanged) {
        content.cPages.pages = pages;
        content.pageCount = pages.filter((p) => !p.deleted).length;
        const ce = await landed(await api.raw.putFile(contentFile.id, enc(content)));
        files[files.indexOf(contentFile)] = ce;
      }
      const order = pages.filter((p) => !p.deleted).sort((a, c) => ((a.idx?.value || "") < (c.idx?.value || "") ? -1 : 1)).map((p) => p.id);
      const tocChanged = await writeToc(rec.rmId, files, conv.headings, order);
      if (touched || tocChanged || contentChanged) {
        setEntry(await landed(await api.raw.putEntries(rec.rmId, files, schema)));
        changed++;
        log(`updated ${n.title}: ${touched} page(s)${tocChanged ? ", headings" : ""}${tagged.changed ? ", tags" : ""}`);
      }
      updates[n.id] = { ...rec, md5: n.md5, title: n.title, converter: CONVERTER };
    } else {
      const parent = await folderFor(n.path);
      const id = randomUUID();
      const content = newContent(conv.pages.map((p) => p.id));
      rec.tags = applyTags(content, conv.tags, []).ours;
      const files = [
        await landed(await api.raw.putFile(`${id}.content`, enc(content))),
        await landed(await api.raw.putFile(`${id}.metadata`, enc(metadata(n.title, parent)))),
      ];
      for (const p of conv.pages) {
        files.push(await landed(await api.raw.putFile(`${id}/${p.id}.rm`, p.rm)));
        rec.sigs[p.id] = p.sig;
      }
      await writeToc(id, files, conv.headings, conv.pages.map((p) => p.id));
      setEntry(await landed(await api.raw.putEntries(id, files, schema)));
      changed++;
      log(`added ${n.title} (${conv.pages.length} page(s))`);
      updates[n.id] = { ...rec, rmId: id, md5: n.md5, title: n.title, trashed: false, converter: CONVERTER };
    }
  }

  if (changed) {
    const root = await landed(await api.raw.putEntries(ROOT, rootEntries, 4));
    await api.raw.putRootHash(root.hash, generation, true); // throws if the tablet synced meanwhile: retried next run
  }
  Object.assign(state.notes, updates);
  state.folders = folders;
  return { notes: all.length, changed, checked: todo.length };
}
