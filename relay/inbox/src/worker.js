// Paper Inbox relay: a Cloudflare Email Worker. index.js wires these handlers
// to the real reMarkable cloud; the tests wire them to a fake one.
//
//   email     mail to the secret address -> checks -> files into reMarkable's cloud
//   scheduled every 15 minutes, retries mail the cloud refused earlier
//   fetch     GET /arrivals (Bearer READ_KEY) -> what arrived, for the tablet's tray
//
// Secrets (wrangler secret put): RM_DEVICE_TOKEN, READ_KEY, ALLOWED_SENDERS.
// Vars (wrangler.toml): INBOX_FOLDER, AUTHSERV_ID, MAX_BYTES.
// KV binding INBOX: arrivals, refused, and the retry queue.

import PostalMime from "postal-mime";
import {
  addressOf,
  authPassed,
  deliver,
  DEFAULT_MAX_BYTES,
  parseAllowlist,
  pickFiles,
} from "./core.js";

const KEEP_ARRIVALS = 200;
const KEEP_REFUSED = 50;
const QUEUE_TTL = 7 * 24 * 3600; // seconds
const GIVE_UP_AFTER = 3 * 24 * 3600 * 1000; // ms

// ---------------------------------------------------------------- KV lists

async function readList(env, key) {
  try {
    const v = await env.INBOX.get(key, "json");
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

async function prepend(env, key, entries, keep) {
  if (!entries.length) return;
  const list = await readList(env, key);
  await env.INBOX.put(key, JSON.stringify(entries.concat(list).slice(0, keep)));
}

function refuse(env, from, reason) {
  console.log("refused", from, reason);
  return prepend(env, "refused", [{ at: new Date().toISOString(), from, reason }], KEEP_REFUSED);
}

function arrivalsFrom(results, meta) {
  return results.map((r) => ({
    ...r,
    from: meta.from,
    fromName: meta.fromName,
    subject: meta.subject,
    at: meta.at,
  }));
}

// ---------------------------------------------------------------- queue

async function enqueue(env, meta, files, done, error) {
  const id = Date.now().toString(36) + "-" + crypto.randomUUID().slice(0, 8);
  for (let i = done; i < files.length; i++) {
    await env.INBOX.put(`q:${id}:${i}`, files[i].bytes, { expirationTtl: QUEUE_TTL });
  }
  const entry = {
    ...meta,
    done,
    tries: 1,
    lastError: String(error && error.message ? error.message : error).slice(0, 300),
    files: files.map((f) => ({ filename: f.filename, kind: f.kind })),
  };
  await env.INBOX.put(`q:${id}`, JSON.stringify(entry), { expirationTtl: QUEUE_TTL });
  console.log("queued", id, entry.lastError);
}

export async function retryQueue(env, cloud) {
  const listed = await env.INBOX.list({ prefix: "q:" });
  const ids = listed.keys.map((k) => k.name).filter((n) => n.split(":").length === 2);
  if (!ids.length) return;
  let client;
  try {
    client = await cloud(env);
  } catch (err) {
    // Signed out or the cloud is down: everything stays queued for the next run
    // (entries expire after a week, so a revoked token can't pile mail up forever).
    console.log("cloud unavailable", String(err && err.message ? err.message : err));
    return;
  }
  for (const key of ids) {
    const entry = await env.INBOX.get(key, "json");
    if (!entry) continue;
    const id = key.slice(2);
    const files = [];
    for (let i = 0; i < entry.files.length; i++) {
      const bytes = i < entry.done ? new Uint8Array(0) : await env.INBOX.get(`q:${id}:${i}`, "arrayBuffer");
      files.push({ ...entry.files[i], bytes: new Uint8Array(bytes || new ArrayBuffer(0)) });
    }
    const drop = async () => {
      await env.INBOX.delete(key);
      for (let i = 0; i < entry.files.length; i++) await env.INBOX.delete(`q:${id}:${i}`);
    };
    try {
      const results = await deliver(client, { subject: entry.subject, files, done: entry.done }, {
        inboxName: env.INBOX_FOLDER || "Inbox",
      });
      await prepend(env, "arrivals", arrivalsFrom(results, entry), KEEP_ARRIVALS);
      await drop();
    } catch (err) {
      await prepend(env, "arrivals", arrivalsFrom(err.delivered || [], entry), KEEP_ARRIVALS);
      if (Date.now() - Date.parse(entry.at) > GIVE_UP_AFTER) {
        await refuse(env, entry.from, "reMarkable's cloud kept refusing it for 3 days: " + (err.message || err));
        await drop();
      } else {
        entry.done = err.done ?? entry.done;
        entry.tries += 1;
        entry.lastError = String(err.message || err).slice(0, 300);
        await env.INBOX.put(key, JSON.stringify(entry), { expirationTtl: QUEUE_TTL });
      }
    }
  }
}

// ---------------------------------------------------------------- handlers

export async function receive(message, env, cloud) {
  const raw = await new Response(message.raw).arrayBuffer();
  const email = await PostalMime.parse(raw, { attachmentEncoding: "arraybuffer" });
  const from = addressOf(email.from) || addressOf(message.from);

  if (!parseAllowlist(env.ALLOWED_SENDERS).has(from)) {
    return refuse(env, from, "sender is not on the list");
  }
  if (!authPassed(email.headers, from, env.AUTHSERV_ID ?? "mx.cloudflare.net")) {
    return refuse(env, from, "sender could not be verified (no DKIM, SPF or DMARC pass)");
  }
  const maxBytes = Number(env.MAX_BYTES) || DEFAULT_MAX_BYTES;
  const { files, skipped } = pickFiles(email.attachments, maxBytes);
  for (const s of skipped) await refuse(env, from, `${s.filename}: ${s.reason}`);
  if (!files.length) {
    if (!skipped.length) await refuse(env, from, "no PDF or EPUB attached");
    return;
  }

  const meta = {
    from,
    fromName: (email.from && email.from.name) || from.split("@")[0],
    subject: email.subject || "",
    at: new Date().toISOString(),
  };
  try {
    const client = await cloud(env);
    const results = await deliver(client, { subject: meta.subject, files }, {
      inboxName: env.INBOX_FOLDER || "Inbox",
    });
    await prepend(env, "arrivals", arrivalsFrom(results, meta), KEEP_ARRIVALS);
  } catch (err) {
    await prepend(env, "arrivals", arrivalsFrom(err.delivered || [], meta), KEEP_ARRIVALS);
    await enqueue(env, meta, files, err.done || 0, err);
  }
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

async function equalSecret(a, b) {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(a)),
    crypto.subtle.digest("SHA-256", enc.encode(b)),
  ]);
  const p = new Uint8Array(x);
  const q = new Uint8Array(y);
  let diff = 0;
  for (let i = 0; i < p.length; i++) diff |= p[i] ^ q[i];
  return diff === 0;
}

export async function serve(request, env) {
  const url = new URL(request.url);
  if (request.method !== "GET") return json({ error: "method" }, 405);
  if (url.pathname === "/") return new Response("Paper Inbox relay\n");
  if (url.pathname !== "/arrivals") return json({ error: "not found" }, 404);
  const auth = request.headers.get("authorization") || "";
  const given = auth.startsWith("Bearer ") ? auth.slice(7) : "";
  if (!env.READ_KEY || !given || !(await equalSecret(given, env.READ_KEY))) {
    return json({ error: "unauthorized" }, 401);
  }
  const since = url.searchParams.get("since") || "";
  let arrivals = await readList(env, "arrivals");
  if (since) arrivals = arrivals.filter((a) => a.at > since);
  const queue = await env.INBOX.list({ prefix: "q:" });
  const waiting = queue.keys.filter((k) => k.name.split(":").length === 2).length;
  return json({ arrivals, waiting, refused: await readList(env, "refused") });
}
