// Nomad ink test script against rmapi-js 15's in-memory cloud.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";
import { remarkable } from "rmapi-js";
import * as rm6 from "../node_modules/rmapi-js/dist/rm6.js";
import { parseRm } from "../node_modules/rmapi-js/dist/raw.js";
import { run, describePage } from "../scripts/nomad-inktest.mjs";

const files = join(dirname(fileURLToPath(import.meta.url)), "../scripts/nomad-inktest");
const rm = { ...rm6, parseRm };

function world() {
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

// the tablet adds one stroke on the "Mine" layer (author 2, its own ids)
async function tabletWrites(api, id) {
  const [root, gen, schema] = await api.raw.getRootHash();
  const { entries } = await api.raw.getEntries({ id: "root", hash: root });
  const i = entries.findIndex((e) => e.id === id);
  const { entries: docFiles } = await api.raw.getEntries(entries[i]);
  const k = docFiles.findIndex((f) => f.id.endsWith(".rm"));
  const scene = parseRm(await api.raw.getHash(docFiles[k]));
  const nomadLine = scene.blocks.find((b) => b.type === "sceneLineItem");
  const mine = { ...nomadLine, parentId: { authorId: 0, counter: 14 },
    item: { ...nomadLine.item, itemId: { authorId: 2, counter: 7 }, leftId: { authorId: 0, counter: 0 }, rightId: { authorId: 0, counter: 0 } } };
  const authors = scene.blocks.map((b) => (b.type === "authorIds" ? { ...b, authors: new Map([...b.authors, [2, "11111111-2222-4333-8444-555555555555"]]) } : b));
  const page = new rm6.RmScene([...authors, mine]);
  const e = await api.raw.putFile(docFiles[k].id, rm6.serializeRmScene(page));
  await e[Symbol.asyncDispose]();
  docFiles[k] = e;
  const doc = await api.raw.putEntries(id, docFiles, schema);
  await doc[Symbol.asyncDispose]();
  entries[i] = doc;
  const rootE = await api.raw.putEntries("root", entries, 4);
  await rootE[Symbol.asyncDispose]();
  await api.raw.putRootHash(rootE.hash, gen);
}

test("upload, tablet ink, Nomad update keeps the tablet's ink", async () => {
  const cloud = world();
  process.env.NOMAD_FILES = files;
  const api = await remarkable(cloud.deviceToken);
  const dir = mkdtempSync(join(tmpdir(), "nomad-"));
  const logs = [];
  const log = (s) => logs.push(s);
  await run("upload", { api, dir, rm, log });
  const state = JSON.parse((await import("node:fs")).readFileSync(join(dir, "state.json"), "utf8"));
  await tabletWrites(api, state.id);
  await run("check", { api, dir, rm, log });
  assert.match(logs.at(-1), /Nomad layer 135 strokes; reMarkable ink on other layers 1 strokes/);
  await run("update", { api, dir, rm, log });
  await run("check", { api, dir, rm, log });
  assert.match(logs.at(-1), /Nomad layer 165 strokes; reMarkable ink on other layers 1 strokes/);
  await run("cleanup", { api, dir, rm, log });
  assert.match(logs.at(-1), /trash/);
});

test("fresh page: Nomad and Mine layers, Mine is current", async () => {
  const { readFileSync } = await import("node:fs");
  const p = parseRm(new Uint8Array(readFileSync(join(files, "v2.rm"))));
  assert.deepEqual(describePage(p).map((l) => [l.label, l.strokes]), [["Nomad", 165], ["Mine", 0]]);
  const info = p.blocks.find((b) => b.type === "sceneInfo");
  assert.deepEqual(info.currentLayer.value, { authorId: 0, counter: 14 });
  assert.deepEqual(p.paperSize, [1620, 2160]);
});
