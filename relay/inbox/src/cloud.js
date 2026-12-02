// The reMarkable cloud, through rmapi-js 14 (plain JavaScript, no WebAssembly,
// so it bundles into Apps Script with the shims in shims.js),
// as the three calls core.js needs.
import { remarkable } from "rmapi-js";

export async function connect(deviceToken) {
  if (!deviceToken) throw new Error("RM_DEVICE_TOKEN is not set");
  const api = await remarkable(deviceToken);
  return {
    async folders() {
      const items = await api.listItems();
      return items
        .filter((e) => e.type === "CollectionType" && e.parent !== "trash")
        .map((e) => ({ id: e.id, name: e.visibleName, parent: e.parent || "" }));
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
