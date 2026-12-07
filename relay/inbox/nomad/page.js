// Build a reMarkable v6 page from Nomad strokes: two layers, "Nomad" (0:11,
// the Nomad's ink) and "Mine" (0:14, empty and current, for reMarkable ink).
// mergePage swaps only the Nomad layer's strokes into a page from the cloud.

export const PAPER = [1620, 2160]; // Paper Pro page, x centred on 0
export const NOMAD_LAYER = "0:11";
export const NOMAD_AUTHOR = "6e6f6d61-642d-4f63-6f74-696c6c6f0001";
const PX_W = 6.0; // Nomad thickness 500 draws about 6 px on its 1404-wide page
const BALLPOINT_2 = 15;

const id = (authorId, counter) => ({ authorId, counter });
const lww = (value, t = 1) => ({ timestamp: id(0, t), value });
const common = (minVersion, currentVersion = 1) => ({ reserved: 0, minVersion, currentVersion, extraData: new Uint8Array() });
export const idKey = (c) => `${c.authorId}:${c.counter}`;

// f32 the way the file stores it, so JS and Python builds agree bit for bit
const f32 = (v) => Math.fround(v);

export function pageBlocks(strokes, device) {
  const k = PAPER[0] / device.w;
  const blocks = [
    { type: "authorIds", authors: new Map([[1, NOMAD_AUTHOR]]), ...common(1) },
    { type: "migrationInfo", migrationId: id(1, 1), isDevice: true, ...common(1) },
    { type: "pageInfo", loadsCount: 1, mergesCount: 0, textCharsCount: 0, textLinesCount: 0, ...common(0) },
    { type: "sceneInfo", currentLayer: lww(id(0, 14)), backgroundVisible: lww(true), rootDocumentVisible: lww(true), paperSize: [...PAPER], ...common(0) },
  ];
  for (const [layer, label, left, item] of [[11, "Nomad", 0, 13], [14, "Mine", 13, 16]]) {
    blocks.push(
      { type: "sceneTree", treeId: id(0, layer), nodeId: id(0, 0), isUpdate: true, parentId: id(0, 1), ...common(1) },
      { type: "treeNode", nodeId: id(0, layer), label: lww(label, layer + 1), visible: lww(true, 0), ...common(1) },
      { type: "sceneGroupItem", parentId: id(0, 1), item: { itemId: id(0, item), leftId: id(0, left), rightId: id(0, 0), deletedLength: 0, value: id(0, layer) }, ...common(1) },
    );
  }
  let prev = id(0, 0);
  strokes.forEach((s, n) => {
    const base = (s.thickness / 500) * PX_W * k;
    const points = s.points.map(([x, y], i) => {
      const pr = Math.min(s.pressure[i] ?? 0, 2048) / 2048;
      const w = base * (0.7 + 0.5 * pr);
      return { x: f32(x * k - PAPER[0] / 2), y: f32(y * k), speed: 0, width: Math.max(1, Math.round(w * 4)), direction: 0, pressure: Math.round(pr * 255) };
    });
    const itemId = id(1, 100 + n);
    blocks.push({
      type: "sceneLineItem", parentId: id(0, 11),
      item: { itemId, leftId: prev, rightId: id(0, 0), deletedLength: 0,
        value: { tool: BALLPOINT_2, color: 0, thicknessScale: 2, startingLength: 0, points, timestampId: id(0, 1) } },
      ...common(2, 2),
    });
    prev = itemId;
  });
  return blocks;
}

// New page = fresh Nomad strokes + everything else from the page in the cloud
// (other layers and their strokes, text, the current layer, the authors).
export function mergePage(current, fresh, RmScene) {
  const isNomadLine = (b) => b.type === "sceneLineItem" && idKey(b.parentId) === NOMAD_LAYER;
  const authors = new Map(current.authors);
  for (const [a, u] of fresh.authors) if (!authors.has(a)) authors.set(a, u);
  const head = [];
  const authorBlock = current.blocks.find((b) => b.type === "authorIds");
  if (authorBlock) head.push({ ...authorBlock, authors });
  const kept = current.blocks.filter((b) => b.type !== "authorIds" && !isNomadLine(b));
  const firstLine = kept.findIndex((b) => b.type === "sceneLineItem" || b.type === "sceneTombstone");
  const at = firstLine === -1 ? kept.length : firstLine;
  return new RmScene([...head, ...kept.slice(0, at), ...fresh.blocks.filter(isNomadLine), ...kept.slice(at)]);
}
