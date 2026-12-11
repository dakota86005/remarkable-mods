// Build a reMarkable v6 page from Nomad strokes: two layers, "Nomad" (0:11,
// the Nomad's ink) and "Mine" (0:14, empty and current, for reMarkable ink).
// mergePage swaps only the Nomad layer's strokes into a page from the cloud.

export const PAPER = [1620, 2160]; // Paper Pro page, x centred on 0
export const NOMAD_LAYER = "0:11";
const RM_PX_PER_MM = 229 / 25.4; // Paper Pro: 229 ppi
export const SCALE = 1.25; // Nomad writing at 1.25x its real size (Dakota's pick)

// Where Nomad page px land on the reMarkable page: scaled, and the Nomad page
// centred on the reMarkable's (x measured from the centre line).
export function placement(device) {
  const nomadPxPerMm = device.w / (device.gridW / 100);
  const k = (SCALE * RM_PX_PER_MM) / nomadPxPerMm;
  return { k, dx: (PAPER[0] - device.w * k) / 2 - PAPER[0] / 2, dy: (PAPER[1] - device.h * k) / 2 };
}
export const NOMAD_AUTHOR = "6e6f6d61-642d-4f63-6f74-696c6c6f0001";
const BALLPOINT_2 = 15;
const BLACK = 0, GRAY = 1;

// Line width in Nomad px, measured against the Nomad's own page pictures:
// pen 10 at thickness 500 draws ~6 px, pen 15 at 1100 ~7 px. Shapes (pen 0)
// are thin outlines. Other pens scale like pen 10, capped.
function nomadWidth(s) {
  if (s.pen === 0) return 2.5;
  if (s.pen === 15) return 7 * (s.thickness / 1100);
  return Math.min(12, 6 * (s.thickness / 500));
}

// A title highlight (two corners) becomes rows of wide gray ink that fill it.
function titleRows([[ax, ay], [bx, by]]) {
  const x0 = Math.min(ax, bx), x1 = Math.max(ax, bx), y0 = Math.min(ay, by), y1 = Math.max(ay, by);
  const W = 16, half = W / 2, rows = [];
  if (x1 - x0 < W || y1 - y0 < W) return rows;
  const n = Math.max(1, Math.ceil((y1 - y0 - W) / (W * 0.75)));
  for (let i = 0; i <= n; i++) {
    const y = y0 + half + ((y1 - y0 - W) * i) / n;
    rows.push({ points: [[x0 + half, y], [x1 - half, y]], width: W });
  }
  return rows;
}

const isTitle = (s) => s.pen === 0 && s.kind === "0001" && s.points.length === 2;

const id = (authorId, counter) => ({ authorId, counter });
const lww = (value, t = 1) => ({ timestamp: id(0, t), value });
const common = (minVersion, currentVersion = 1) => ({ reserved: 0, minVersion, currentVersion, extraData: new Uint8Array() });
export const idKey = (c) => `${c.authorId}:${c.counter}`;

// f32 the way the file stores it, so JS and Python builds agree bit for bit
const f32 = (v) => Math.fround(v);

export function pageBlocks(strokes, device) {
  const { k, dx, dy } = placement(device);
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
  // titles first, so the writing sits on top of their shading
  const lines = [];
  for (const t of strokes.filter(isTitle)) {
    for (const r of titleRows(t.points)) lines.push({ color: GRAY, points: r.points.map(([x, y]) => ({ x, y, w: r.width, pr: 1 })) });
  }
  for (const s of strokes) {
    if (isTitle(s)) continue;
    const base = nomadWidth(s);
    lines.push({
      color: BLACK,
      points: s.points.map(([x, y], i) => {
        const pr = s.pen === 0 ? 1 : Math.min(s.pressure[i] ?? 0, 2048) / 2048;
        return { x, y, w: s.pen === 0 ? base : base * (0.7 + 0.5 * pr), pr };
      }),
    });
  }
  let prev = id(0, 0);
  lines.forEach((l, n) => {
    const points = l.points.map(({ x, y, w, pr }) => ({
      x: f32(x * k + dx), y: f32(y * k + dy), speed: 0, width: Math.max(1, Math.round(w * k * 4)), direction: 0, pressure: Math.round(pr * 255),
    }));
    const itemId = id(1, 100 + n);
    blocks.push({
      type: "sceneLineItem", parentId: id(0, 11),
      item: { itemId, leftId: prev, rightId: id(0, 0), deletedLength: 0,
        value: { tool: BALLPOINT_2, color: l.color, thicknessScale: 2, startingLength: 0, points, timestampId: id(0, 1) } },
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
