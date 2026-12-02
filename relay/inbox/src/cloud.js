// The reMarkable cloud, through rmapi-js 14 (plain JavaScript, no WebAssembly,
// so it bundles into Apps Script with the shims in shims.js),
// as the three calls core.js needs.
import { remarkable, ResponseError } from "rmapi-js";

// Items are content addressed: a ref's hash changes whenever the item does, so
// what we read for a hash never goes stale. Kept across connections so each
// check only reads the items that changed.
const metaByHash = new Map();
const MAX_CACHED = 20000;

// A failed request (network, or an HTTP error after rmapi-js's own retries)
// must not look like a missing folder, or a second Inbox would be made. A 404
// is the item itself being gone, which is fine to skip.
const isRequestError = (err) =>
  (err instanceof ResponseError && err.status !== 404) || err instanceof TypeError || (err && err.name === "AbortError");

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

// `parallel` caps the metadata reads in flight. Apps Script leaves it unset:
// its fetch shim sends each burst of requests as one UrlFetchApp.fetchAll.
export async function connect(deviceToken, { parallel = Infinity } = {}) {
  if (!deviceToken) throw new Error("RM_DEVICE_TOKEN is not set");
  const api = await remarkable(deviceToken);

  async function readMeta(ref) {
    if (ref.hash && metaByHash.has(ref.hash)) return metaByHash.get(ref.hash);
    let meta = null;
    try {
      const { entries } = await api.raw.getEntries(ref);
      const entry = entries.find((e) => e.id.endsWith(".metadata"));
      if (entry) {
        const m = JSON.parse(await api.raw.getText(entry));
        meta = { id: ref.id, type: m.type, name: m.visibleName, parent: m.parent || "", deleted: m.deleted };
      }
    } catch (err) {
      if (isRequestError(err)) throw err;
      meta = null; // one unreadable item shouldn't stop the mail
    }
    if (ref.hash) {
      if (metaByHash.size >= MAX_CACHED) metaByHash.clear();
      metaByHash.set(ref.hash, meta);
    }
    return meta;
  }

  return {
    // Read each item's .metadata ourselves: rmapi-js 14's listItems() validates
    // strictly and rejects the newer fields reMarkable's cloud now sends
    // (fileType, pageCount, extraMetadata...). We only need four fields.
    async folders() {
      const refs = await api.listRefs(true);
      const metas = await mapLimit(refs, parallel, readMeta);
      const all = metas.filter((m) => m && m.type === "CollectionType");
      const byId = new Map(all.map((m) => [m.id, m]));
      // a folder inside a trashed folder is in the trash too
      const trashed = (m) => {
        for (let f = m, d = 0; f && d < 50; f = byId.get(f.parent), d++) {
          if (f.parent === "trash" || f.deleted) return true;
        }
        return false;
      };
      return all.filter((m) => !trashed(m)).map(({ id, name, parent }) => ({ id, name: String(name || ""), parent }));
    },
    async createFolder(name) {
      const ref = await api.putFolder(name, { parent: "" });
      return ref.id;
    },
    async put(name, kind, bytes, folderId) {
      const ref =
        kind === "epub"
          ? await api.putEpub(name, bytes, { parent: folderId })
          : await api.putPdf(name, bytes, { parent: folderId });
      return ref.id;
    },
  };
}
