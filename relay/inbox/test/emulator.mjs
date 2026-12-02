// A small Apps Script emulator: runs the built dist/Code.js in a bare V8
// context (no fetch, TextEncoder, crypto, timers or URL, like Apps Script) with
// fake Gmail, properties and triggers, and a UrlFetchApp that calls rmapi-js's
// in-memory reMarkable cloud synchronously on a worker thread.
import { readFileSync } from "node:fs";
import { createHash, randomUUID } from "node:crypto";
import vm from "node:vm";
import { MessageChannel, Worker, receiveMessageOnPort } from "node:worker_threads";

const CODE = new URL("../dist/Code.js", import.meta.url);

function fakeResp(status, text) {
  const body = new TextEncoder().encode(text);
  return {
    getResponseCode: () => status,
    getAllHeaders: () => ({}),
    getContent: () => signed(body),
    getContentText: () => text,
  };
}

function signed(bytes) {
  return Array.from(bytes, (b) => (b > 127 ? b - 256 : b));
}
function unsigned(arr) {
  return Uint8Array.from(arr, (b) => b & 255);
}

export class Cloud {
  constructor() {
    const { port1, port2 } = new MessageChannel();
    this.port = port1;
    this.flag = new SharedArrayBuffer(4);
    this.worker = new Worker(new URL("./cloud-worker.mjs", import.meta.url), {
      workerData: { port: port2, flag: this.flag },
      transferList: [port2],
    });
    this.requests = 0;
    this.batches = 0;
  }
  call(msg, transfer) {
    const sig = new Int32Array(this.flag);
    Atomics.store(sig, 0, 0);
    this.port.postMessage(msg, transfer || []);
    Atomics.wait(sig, 0, 0, 20000);
    const r = receiveMessageOnPort(this.port);
    if (!r) throw new Error("fake cloud did not answer");
    if (!r.message.ok) throw new Error(r.message.error);
    return r.message.value;
  }
  folder(name, parent) {
    return this.call({ type: "folder", name, parent });
  }
  items() {
    return this.call({ type: "items" }).filter((i) => !i.deleted);
  }
  deviceToken() {
    return this.call({ type: "deviceToken" });
  }
  offline(on) {
    this.call({ type: "offline", on });
  }
  close() {
    return this.worker.terminate();
  }
}

class Props {
  constructor() {
    this.m = new Map();
  }
  getProperty(k) {
    return this.m.has(k) ? this.m.get(k) : null;
  }
  setProperty(k, v) {
    v = String(v);
    if (Buffer.byteLength(v) > 9 * 1024) throw new Error(`property ${k} over 9 KB (${Buffer.byteLength(v)})`);
    this.m.set(k, v);
    return this;
  }
  deleteProperty(k) {
    this.m.delete(k);
    return this;
  }
  getProperties() {
    return Object.fromEntries(this.m);
  }
}

let nextId = 1;
export class Mailbox {
  constructor(me) {
    this.me = me;
    this.threads = [];
    this.labels = new Map();
  }
  // message: {from, to, cc, subject, files: [[name, bytes]], sent, auth: [[key, value]], inline}
  send(m) {
    const thread = m.thread || { id: "t" + nextId++, messages: [], labels: new Set(), archived: false };
    const msg = {
      id: "m" + nextId++,
      from: m.from,
      to: m.to,
      cc: m.cc || "",
      subject: m.subject || "",
      date: m.date || new Date(),
      files: m.files || [],
      labelIds: m.sent ? ["SENT", "INBOX"] : ["INBOX"],
      headers: (m.auth || []).map(([name, value]) => ({ name, value })),
      draft: false,
    };
    thread.messages.push(msg);
    if (!m.thread) this.threads.push(thread);
    return thread;
  }
  search(query) {
    const to = (query.match(/to:(\S+)/) || [])[1];
    const without = [...query.matchAll(/-label:(\S+)/g)].map((x) => x[1].toLowerCase());
    return this.threads.filter((t) => {
      if (to && !t.messages.some((m) => (m.to + "," + m.cc).toLowerCase().includes(to.toLowerCase()))) return false;
      for (const l of t.labels) if (without.includes(l.toLowerCase().replace("/", "-"))) return false;
      return true;
    });
  }
}

export function appsScript({ me = "dakota@gmail.com", cloud, mailbox }) {
  const props = new Props();
  const logs = [];
  const triggers = [];
  const box = mailbox || new Mailbox(me);
  const labelObj = (name) => ({ getName: () => name, _name: name });

  const wrapMsg = (m) => ({
    getId: () => m.id,
    getFrom: () => m.from,
    getTo: () => m.to,
    getCc: () => m.cc,
    getBcc: () => "",
    getSubject: () => m.subject,
    getDate: () => m.date,
    isDraft: () => m.draft,
    getAttachments: () =>
      m.files.map(([name, bytes]) => ({ getName: () => name, getBytes: () => signed(bytes) })),
  });
  const wrapThread = (t) => ({
    getMessages: () => t.messages.map(wrapMsg),
    addLabel: (l) => t.labels.add(l._name),
    moveToArchive: () => {
      t.archived = true;
    },
  });

  const ctx = {
    Logger: { log: (s) => logs.push(String(s)) },
    Session: { getEffectiveUser: () => ({ getEmail: () => me }) },
    PropertiesService: { getScriptProperties: () => props },
    LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) },
    Utilities: {
      DigestAlgorithm: { SHA_256: "sha256" },
      computeDigest: (alg, bytes) => signed(createHash(alg).update(unsigned(bytes)).digest()),
      sleep() {},
      getUuid: () => randomUUID(),
    },
    UrlFetchApp: {
      fetchAll(requests) {
        cloud.batches++;
        return requests.map(({ url, ...params }) => ctx.UrlFetchApp.fetch(url, params));
      },
      fetch(url, params) {
        const headers = { ...(params.headers || {}) };
        if (params.contentType) headers["content-type"] = params.contentType;
        let body;
        if (params.payload !== undefined) {
          const bytes = typeof params.payload === "string" ? new TextEncoder().encode(params.payload) : unsigned(params.payload);
          body = bytes.buffer;
        }
        cloud.requests++;
        // Emulate the pass-through proxy and Google being blocked.
        if (url.startsWith("https://proxy.test/")) {
          if (headers["x-paper-key"] !== "proxy-key") return fakeResp(403, "forbidden");
          delete headers["x-paper-key"];
          cloud.viaProxy = (cloud.viaProxy || 0) + 1;
          url = "https://" + url.slice("https://proxy.test/".length);
        } else if (cloud.blockGoogle && /remarkable/.test(url)) {
          return fakeResp(403, "403 Forbidden");
        }
        const r = cloud.call(
          { type: "fetch", url, method: String(params.method || "get").toUpperCase(), headers, body },
          body ? [body] : [],
        );
        return {
          getResponseCode: () => r.status,
          getAllHeaders: () => r.headers,
          getContent: () => signed(r.body),
          getContentText: () => new TextDecoder().decode(r.body),
        };
      },
    },
    GmailApp: {
      search: (q) => box.search(q).map(wrapThread),
      getUserLabelByName: (n) => (box.labels.has(n) ? labelObj(n) : null),
      createLabel: (n) => {
        box.labels.set(n, true);
        return labelObj(n);
      },
    },
    Gmail: {
      Users: {
        Messages: {
          get: (user, id) => {
            const m = box.threads.flatMap((t) => t.messages).find((x) => x.id === id);
            return { id, labelIds: m.labelIds, payload: { headers: m.headers } };
          },
        },
      },
    },
    ContentService: {
      MimeType: { JSON: "json" },
      createTextOutput: (text) => ({ text, setMimeType() { return this; } }),
    },
    ScriptApp: {
      getProjectTriggers: () => triggers.map((t) => ({ getHandlerFunction: () => t.fn, _t: t })),
      deleteTrigger: (t) => triggers.splice(triggers.indexOf(t._t), 1),
      newTrigger: (fn) => {
        const t = { fn };
        const chain = {
          timeBased: () => chain,
          everyMinutes: (n) => {
            t.every = n;
            return chain;
          },
          create: () => triggers.push(t),
        };
        return chain;
      },
    },
  };
  vm.createContext(ctx);
  for (const name of ["fetch", "TextEncoder", "TextDecoder", "crypto", "setTimeout", "URL"]) {
    if (vm.runInContext(`typeof ${name}`, ctx) !== "undefined") throw new Error(`context leaks ${name}`);
  }
  vm.runInContext(readFileSync(CODE, "utf8"), ctx, { filename: "Code.js" });
  return { ctx, props, logs, triggers, box, json: (k) => JSON.parse(props.getProperty(k) || "null") };
}
