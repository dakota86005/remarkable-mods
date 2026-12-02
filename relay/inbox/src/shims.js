// The few web APIs rmapi-js expects, built from Apps Script's services:
// fetch (UrlFetchApp), crypto.subtle.digest and random ids (Utilities),
// TextEncoder/TextDecoder, setTimeout and AbortController. Each one is only
// installed when the runtime lacks it, so the same bundle runs in node tests.
/* global UrlFetchApp, Utilities */

const g = globalThis;

function toBytes(signed) {
  const out = new Uint8Array(signed.length);
  for (let i = 0; i < signed.length; i++) out[i] = signed[i] & 255;
  return out;
}

function toSigned(bytes) {
  const out = new Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) out[i] = bytes[i] > 127 ? bytes[i] - 256 : bytes[i];
  return out;
}

// ------------------------------------------------------------ text

if (typeof g.TextEncoder === "undefined") {
  g.TextEncoder = class TextEncoder {
    get encoding() {
      return "utf-8";
    }
    encode(str = "") {
      const s = String(str);
      const out = [];
      for (let i = 0; i < s.length; i++) {
        let c = s.charCodeAt(i);
        if (c >= 0xd800 && c < 0xdc00 && i + 1 < s.length) {
          const d = s.charCodeAt(i + 1);
          if (d >= 0xdc00 && d < 0xe000) {
            c = 0x10000 + ((c - 0xd800) << 10) + (d - 0xdc00);
            i++;
          }
        }
        if (c < 0x80) out.push(c);
        else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 63));
        else if (c < 0x10000) out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
        else out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      }
      return new Uint8Array(out);
    }
  };
}

if (typeof g.TextDecoder === "undefined") {
  g.TextDecoder = class TextDecoder {
    constructor(label = "utf-8") {
      this.encoding = String(label).toLowerCase();
    }
    decode(input) {
      if (!input) return "";
      const b = input instanceof Uint8Array ? input : new Uint8Array(input.buffer ? input.buffer : input);
      let s = "";
      for (let i = 0; i < b.length; ) {
        const c = b[i++];
        let cp;
        if (c < 0x80) cp = c;
        else if (c < 0xe0) cp = ((c & 31) << 6) | (b[i++] & 63);
        else if (c < 0xf0) cp = ((c & 15) << 12) | ((b[i++] & 63) << 6) | (b[i++] & 63);
        else cp = ((c & 7) << 18) | ((b[i++] & 63) << 12) | ((b[i++] & 63) << 6) | (b[i++] & 63);
        s += String.fromCodePoint(cp);
      }
      return s;
    }
  };
}

// ------------------------------------------------------------ timers

if (typeof g.setTimeout === "undefined") {
  // Apps Script has no event loop timers; everything here is synchronous I/O,
  // so waiting first and then calling back on the microtask queue is faithful.
  g.setTimeout = (fn, ms = 0) => {
    if (ms > 0 && typeof Utilities !== "undefined") Utilities.sleep(Math.min(ms, 30000));
    Promise.resolve().then(fn);
    return { unref() {} };
  };
  g.clearTimeout = () => {};
}

if (typeof g.AbortController === "undefined") {
  g.AbortController = class AbortController {
    constructor() {
      this.signal = { aborted: false, addEventListener() {}, removeEventListener() {} };
    }
    abort() {
      this.signal.aborted = true;
    }
  };
}

// ------------------------------------------------------------ crypto

if (typeof g.crypto === "undefined") g.crypto = {};
if (!g.crypto.subtle) {
  g.crypto.subtle = {
    async digest(algorithm, data) {
      const name = String(algorithm && algorithm.name ? algorithm.name : algorithm).toUpperCase();
      if (name !== "SHA-256") throw new Error("only SHA-256 is shimmed, not " + name);
      const bytes = data instanceof Uint8Array ? data : new Uint8Array(data.buffer ? data.buffer : data);
      const out = toBytes(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, toSigned(bytes)));
      return out.buffer;
    },
  };
}
if (!g.crypto.randomUUID) {
  g.crypto.randomUUID = () => Utilities.getUuid().toLowerCase();
}
if (!g.crypto.getRandomValues) {
  g.crypto.getRandomValues = (arr) => {
    // uuids for new items only: Utilities' v4 uuid is the randomness source
    let pool = [];
    for (let i = 0; i < arr.length; i++) {
      if (!pool.length) pool = Utilities.getUuid().replace(/-/g, "").match(/../g).map((h) => parseInt(h, 16));
      arr[i] = pool.pop();
    }
    return arr;
  };
}

// ------------------------------------------------------------ fetch

class ShimHeaders {
  constructor(obj = {}) {
    this.map = {};
    for (const k of Object.keys(obj)) this.map[k.toLowerCase()] = String(obj[k]);
  }
  get(k) {
    const v = this.map[String(k).toLowerCase()];
    return v === undefined ? null : v;
  }
  has(k) {
    return String(k).toLowerCase() in this.map;
  }
  forEach(fn) {
    for (const k of Object.keys(this.map)) fn(this.map[k], k);
  }
}

class ShimResponse {
  constructor(status, headers, bytes) {
    this.status = status;
    this.statusText = String(status);
    this.ok = status >= 200 && status < 300;
    this.headers = new ShimHeaders(headers);
    this._bytes = bytes;
  }
  async arrayBuffer() {
    return this._bytes.buffer.slice(this._bytes.byteOffset, this._bytes.byteOffset + this._bytes.byteLength);
  }
  async text() {
    return new TextDecoder().decode(this._bytes);
  }
  async json() {
    return JSON.parse(await this.text());
  }
}

function plainHeaders(h) {
  const out = {};
  if (!h) return out;
  if (typeof h.forEach === "function" && !Array.isArray(h)) h.forEach((v, k) => (out[k] = v));
  else if (Array.isArray(h)) for (const [k, v] of h) out[k] = v;
  else Object.assign(out, h);
  return out;
}

// rmapi-js reads many small files at once (Promise.all over every item).
// UrlFetchApp.fetch is synchronous, so one request at a time would make a
// large library take minutes. Instead each fetch() queues its request, and
// after the chains that are running have had a few microtask turns to queue
// theirs too, the whole batch goes out in parallel with UrlFetchApp.fetchAll.
const queue = [];
const HOPS = 64;
let stats = { requests: 0, batches: 0, largest: 0 };

function toParams(init) {
  const headers = plainHeaders(init.headers);
  const params = {
    method: String(init.method || "GET").toLowerCase(),
    muteHttpExceptions: true,
    followRedirects: true,
    validateHttpsCertificates: true,
  };
  let contentType;
  for (const k of Object.keys(headers)) {
    const lk = k.toLowerCase();
    if (lk === "content-type") {
      contentType = headers[k];
      delete headers[k];
    } else if (lk === "content-length" || lk === "host") {
      delete headers[k];
    }
  }
  params.headers = headers;
  const body = init.body;
  if (body !== undefined && body !== null) {
    if (typeof body === "string") params.payload = body;
    else {
      const bytes = body instanceof Uint8Array ? body : new Uint8Array(body.buffer ? body.buffer : body);
      params.payload = toSigned(bytes);
    }
    params.contentType = contentType || "application/octet-stream";
  } else if (contentType) {
    params.contentType = contentType;
  }
  return params;
}

function flush() {
  const batch = queue.splice(0, queue.length);
  if (!batch.length) return;
  stats.requests += batch.length;
  stats.batches += 1;
  stats.largest = Math.max(stats.largest, batch.length);
  let responses;
  try {
    responses =
      batch.length === 1
        ? [UrlFetchApp.fetch(batch[0].url, batch[0].params)]
        : UrlFetchApp.fetchAll(batch.map((b) => ({ url: b.url, ...b.params })));
  } catch (err) {
    for (const b of batch) b.reject(err);
    return;
  }
  batch.forEach((b, i) => {
    const r = responses[i];
    b.resolve(new ShimResponse(r.getResponseCode(), r.getAllHeaders(), toBytes(r.getContent())));
  });
}

function later(hops, fn) {
  let p = Promise.resolve();
  for (let i = 0; i < hops; i++) p = p.then(() => undefined);
  p.then(fn);
}

// reMarkable's servers refuse requests from Google's script servers (a bare
// 403), so its calls can go through a small pass-through proxy instead
// (proxy/worker.js): https://<proxy>/<reMarkable host>/<path>.
const RM_HOSTS = [
  "https://webapp-prod.cloud.remarkable.engineering",
  "https://eu.tectonic.remarkable.com",
  "https://internal.cloud.remarkable.com",
];
let proxy = null;

/** send reMarkable's calls through `url` (with `key`), or directly when url is empty */
export function useProxy(url, key) {
  proxy = url ? { url: String(url).replace(/\/+$/, ""), key: String(key || "") } : null;
}

function route(url, params) {
  if (!proxy) return url;
  for (const host of RM_HOSTS) {
    if (url === host || url.startsWith(host + "/")) {
      params.headers["x-paper-key"] = proxy.key;
      return proxy.url + "/" + host.slice("https://".length) + url.slice(host.length);
    }
  }
  return url;
}

if (typeof g.fetch === "undefined") {
  g.fetch = (url, init = {}) =>
    new Promise((resolve, reject) => {
      const params = toParams(init);
      queue.push({ url: route(String(url), params), params, resolve, reject });
      if (queue.length === 1) later(HOPS, flush);
    });
}

/** how many requests went out, in how many batches (for logs and tests) */
export function fetchStats() {
  return { ...stats };
}

export { toBytes, toSigned };
