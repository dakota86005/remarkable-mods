// paper-notes: the tablet sends its handwriting index here, the cloud supplies
// titles and PDF text, and Claude asks questions over MCP. Read-only on the
// reMarkable account: nothing is ever uploaded, moved or deleted there.
//
// Environment (/etc/paper-notes/env):
//   RM_DEVICE_TOKEN  reMarkable app login (device token)
//   INGEST_KEY       what the tablet sends as "Authorization: Bearer ..."
//   MCP_SECRET       long random path segment: the connector URL is /notes/mcp/<MCP_SECRET>
//   ANTHROPIC_API_KEY (optional) turns on the tablet's Ask page (POST /notes/ask)
//   PORT (8787) DATA_DIR (/var/lib/paper-notes) RMSCENE_PATH (PYTHONPATH for highlights.py)
import { createServer } from "node:http";
import { createHash, timingSafeEqual } from "node:crypto";
import { join } from "node:path";
import { openStore } from "./store.js";
import { readIndex } from "./ingest.js";
import { makeTools } from "./tools.js";
import { handleMcp } from "./mcp.js";

const MAX_UPLOAD = 64 * 1024 * 1024;
const digest = (s) => createHash("sha256").update(String(s)).digest();
const same = (a, b) => !!a && !!b && timingSafeEqual(digest(a), digest(b));

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (c) => {
      size += c.length;
      if (size > limit) {
        reject(Object.assign(new Error("too large"), { status: 413 }));
        req.destroy();
      } else chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

export function makeApp({ store, ingestKey, mcpSecret, ask = null, onIngest = () => {}, log = console.log }) {
  const tools = makeTools(store);
  return createServer(async (req, res) => {
    const send = (status, body) => {
      if (res.headersSent) return;
      res.writeHead(status, { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" });
      res.end(JSON.stringify(body));
    };
    let url;
    try {
      url = new URL(req.url, "http://localhost");
    } catch {
      return send(400, { error: "bad request" });
    }
    const path = url.pathname.replace(/^\/notes(?=\/)/, "");
    try {
      if (path === "/health" && req.method === "GET") return send(200, { ok: true });

      if (path === "/ingest") {
        if (req.method !== "POST") return send(405, { error: "method" });
        const auth = String(req.headers.authorization || "");
        if (!same(auth.startsWith("Bearer ") ? auth.slice(7) : "", ingestKey)) return send(401, { error: "unauthorized" });
        const { rows, generation } = readIndex(await readBody(req, MAX_UPLOAD));
        const result = store.replaceIndex(rows);
        if (generation) store.setMeta("tablet_generation", generation);
        log(`ingest: ${JSON.stringify(result)}`);
        onIngest();
        return send(200, { ok: true, ...result });
      }

      if (path === "/ask") {
        if (req.method !== "POST") return send(405, { error: "method" });
        const auth = String(req.headers.authorization || "");
        if (!same(auth.startsWith("Bearer ") ? auth.slice(7) : "", ingestKey)) return send(401, { error: "unauthorized" });
        if (!ask) return send(503, { error: "Ask isn't set up on the server yet (no Claude API key)." });
        let body;
        try {
          body = JSON.parse((await readBody(req, 64 * 1024)).toString("utf8"));
        } catch {
          return send(400, { error: "bad request" });
        }
        req.setTimeout(0);
        res.setTimeout(0);
        return send(200, await ask({ question: body.question, document: body.document }));
      }

      if (path.startsWith("/mcp/")) {
        if (!same(path.slice(5), mcpSecret)) return send(404, { error: "not found" });
        if (req.method !== "POST") return send(405, { jsonrpc: "2.0", error: { code: -32000, message: "Method not allowed." }, id: null });
        let body;
        try {
          body = JSON.parse((await readBody(req, 1024 * 1024)).toString("utf8"));
        } catch {
          return send(400, { jsonrpc: "2.0", error: { code: -32700, message: "Parse error" }, id: null });
        }
        return await handleMcp(tools, req, res, body);
      }
      return send(404, { error: "not found" });
    } catch (err) {
      log(`error on ${req.method} ${path.startsWith("/mcp/") ? "/mcp/…" : path}: ${err.message}`);
      return send(err.status || (/SQLite|search table/.test(err.message) ? 400 : 500), { error: err.status === 413 ? "too large" : err.message });
    }
  });
}

// Cloud side: library catalog, then PDF text and highlights for what changed.
export function makeSync({ store, connect, makeReader, log = console.log }) {
  let running = null;
  let again = false;
  const seenRef = new Map(); // doc id -> ref hash already processed

  async function once() {
    const cloud = await connect();
    const docs = await cloud.catalog();
    store.putDocs(docs);
    store.setMeta("last_catalog", new Date().toISOString());
    const reader = makeReader(cloud.api);
    let updated = 0;
    for (const d of docs) {
      if (d.inTrash || !d.ref || !["pdf", "epub"].includes(d.kind)) continue;
      if (seenRef.get(d.id) === d.ref.hash) continue;
      try {
        if ((await reader.refresh(d.ref)) === "updated") updated++;
        seenRef.set(d.id, d.ref.hash);
      } catch (err) {
        log(`sync: ${d.title}: ${err.message}`);
      }
    }
    log(`sync: ${docs.length} documents, ${updated} PDFs/ebooks read`);
  }

  return function sync() {
    if (running) {
      again = true;
      return running;
    }
    running = (async () => {
      do {
        again = false;
        try {
          await once();
        } catch (err) {
          log(`sync failed: ${err.message}`);
        }
      } while (again);
      running = null;
    })();
    return running;
  };
}

async function main() {
  const env = process.env;
  for (const k of ["RM_DEVICE_TOKEN", "INGEST_KEY", "MCP_SECRET"]) {
    if (!env[k]) throw Object.assign(new Error(`${k} is not set`), { config: true });
  }
  if (env.MCP_SECRET.length < 24) throw Object.assign(new Error("MCP_SECRET must be at least 24 characters"), { config: true });
  const { connectCloud } = await import("./catalog.js");
  const { makeDocReader } = await import("./docs.js");
  const store = openStore(join(env.DATA_DIR || "/var/lib/paper-notes", "notes.db"));
  const sync = makeSync({
    store,
    connect: () => connectCloud(env.RM_DEVICE_TOKEN), // fresh user token each run (they expire)
    makeReader: (api) => makeDocReader({ api, store, pythonPath: env.RMSCENE_PATH || "", log: console.log }),
  });
  let timer = null;
  const soon = () => {
    clearTimeout(timer);
    timer = setTimeout(sync, 30_000); // let a burst of uploads settle
  };
  let ask = null;
  if (env.ANTHROPIC_API_KEY) {
    const { makeAsk } = await import("./ask.js");
    ask = makeAsk({ tools: makeTools(store), log: console.log });
  }
  makeApp({ store, ingestKey: env.INGEST_KEY, mcpSecret: env.MCP_SECRET, ask, onIngest: soon })
    .listen(Number(env.PORT || 8787), "127.0.0.1", () => console.log(`paper-notes listening on 127.0.0.1:${env.PORT || 8787}`));
  sync();
  setInterval(sync, 30 * 60_000);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((err) => {
    console.error(err.message);
    process.exit(err.config ? 2 : 1); // 2: a missing setting, restarting won't help
  });
}
