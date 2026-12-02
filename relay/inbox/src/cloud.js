// The reMarkable cloud, through rmapi-js 14 (plain JavaScript, no WebAssembly,
// so it bundles into Apps Script with the shims in shims.js),
// as the three calls core.js needs.
import { remarkable } from "rmapi-js";

export async function connect(deviceToken) {
  if (!deviceToken) throw new Error("RM_DEVICE_TOKEN is not set");
  const api = await remarkable(deviceToken);
  return {
    // Read each item's .metadata ourselves: rmapi-js 14's listItems() validates
    // strictly and rejects the newer fields reMarkable's cloud now sends
    // (fileType, pageCount, extraMetadata...). We only need four fields.
    async folders() {
      const refs = await api.listRefs(true);
      const metas = await Promise.all(
        refs.map(async (ref) => {
          try {
            const { entries } = await api.raw.getEntries(ref);
            const entry = entries.find((e) => e.id.endsWith(".metadata"));
            if (!entry) return null;
            const m = JSON.parse(await api.raw.getText(entry));
            return { id: ref.id, type: m.type, name: m.visibleName, parent: m.parent || "", deleted: m.deleted };
          } catch {
            return null; // one unreadable item shouldn't stop the mail
          }
        }),
      );
      return metas
        .filter((m) => m && m.type === "CollectionType" && m.parent !== "trash" && !m.deleted)
        .map(({ id, name, parent }) => ({ id, name: String(name || ""), parent }));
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
