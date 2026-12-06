// Titles, folders and page order from the reMarkable cloud (read-only), so a
// page in the index can be named "Night float notes, page 4, in Work/Rotations".
// Only .metadata and .content are read; ink and PDFs are never downloaded.
import { remarkable } from "rmapi-js";

const byHash = new Map(); // content addressed, so a cached hash never goes stale

async function mapLimit(items, limit, fn) {
  const out = new Array(items.length);
  let next = 0;
  const worker = async () => {
    while (next < items.length) {
      const i = next++;
      out[i] = await fn(items[i]);
    }
  };
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return out;
}

// .content keeps page order in one of two shapes: the old `pages: [id...]` or
// the newer `cPages.pages: [{id, idx: {value}, deleted}]`, sorted by idx.value.
export function pageOrderOf(content) {
  if (!content || typeof content !== "object") return [];
  const cp = content.cPages && Array.isArray(content.cPages.pages) ? content.cPages.pages : null;
  if (cp) {
    return cp
      .filter((p) => p && p.id && !p.deleted)
      .map((p) => ({ id: String(p.id), key: String((p.idx && p.idx.value) || "") }))
      .sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0))
      .map((p) => p.id);
  }
  return Array.isArray(content.pages) ? content.pages.map(String) : [];
}

// Folder path for each item ("" = My files), and whether it sits in the trash.
export function resolveFolders(metas) {
  const byId = new Map(metas.map((m) => [m.id, m]));
  const pathOf = (m) => {
    const names = [];
    let trash = false;
    for (let f = byId.get(m.parent), d = 0; d < 50; f = byId.get(f && f.parent), d++) {
      if (m.parent === "trash") trash = true;
      if (!f) break;
      if (f.parent === "trash" || f.deleted) trash = true;
      names.unshift(f.name);
    }
    return { folder: names.join("/"), trash: trash || m.parent === "trash" || !!m.deleted };
  };
  return metas.map((m) => ({ ...m, ...pathOf(m) }));
}

export async function connectCloud(deviceToken, { parallel = 8, log = () => {} } = {}) {
  if (!deviceToken) throw new Error("RM_DEVICE_TOKEN is not set");
  const api = await remarkable(deviceToken);

  async function readItem(ref, wantContent) {
    const cacheKey = `${ref.hash}:${wantContent ? 1 : 0}`;
    if (ref.hash && byHash.has(cacheKey)) return byHash.get(cacheKey);
    let item = null;
    try {
      const { entries } = await api.raw.getEntries(ref);
      const metaEntry = entries.find((e) => e.id.endsWith(".metadata"));
      if (metaEntry) {
        const m = JSON.parse(await api.raw.getText(metaEntry));
        item = {
          id: ref.id,
          type: m.type,
          name: String(m.visibleName || ""),
          parent: m.parent || "",
          deleted: !!m.deleted,
          modified: m.lastModified ? new Date(Number(m.lastModified)).toISOString() : "",
          created: m.createdTime ? new Date(Number(m.createdTime)).toISOString() : "",
          pageOrder: [],
          fileType: "",
        };
        const contentEntry = wantContent && entries.find((e) => e.id.endsWith(".content"));
        if (contentEntry) {
          const c = JSON.parse(await api.raw.getText(contentEntry));
          item.pageOrder = pageOrderOf(c);
          item.fileType = String(c.fileType || "");
        }
      }
    } catch (err) {
      log(`cloud: could not read ${ref.id}: ${err.message}`);
      return null; // not cached: try again next time
    }
    if (ref.hash) {
      if (byHash.size > 20000) byHash.clear();
      byHash.set(cacheKey, item);
    }
    return item;
  }

  return {
        api,
    async catalog() {
      const refs = await api.listRefs(true);
      // page order is needed for notebooks with indexed pages; PDFs and ebooks
      // always need it (highlights and handwriting are keyed by page id)
      const items = (await mapLimit(refs, parallel, (r) => readItem(r, true))).filter(Boolean);
      const refById = new Map(refs.map((r) => [r.id, r]));
      return resolveFolders(items)
        .filter((m) => m.type === "DocumentType")
        .map((m) => ({
          id: m.id,
          title: m.name,
          folder: m.folder,
          kind: m.fileType || "notebook",
          modified: m.modified,
          pageOrder: m.pageOrder,
          inTrash: m.trash,
          created: m.created,
          ref: refById.get(m.id),
        }));
    },
  };
}
