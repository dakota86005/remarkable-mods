// A small client for Supernote Cloud (cloud.supernote.com), the way its own
// web page talks to it: list folders, get a download link, log in.
// Unofficial: endpoints follow the open-source `supernote` Python client.
import { createHash } from "node:crypto";

export const CLOUD = "https://cloud.supernote.com";
const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";

const md5 = (s) => createHash("md5").update(s, "utf8").digest("hex");
const sha256 = (s) => createHash("sha256").update(s, "utf8").digest("hex");
export const hashPassword = (password, randomCode) => sha256(md5(password) + randomCode);

// Supernote ids are 64-bit (19 digits): more than a JS number holds exactly.
// Keep them as strings here, and write them into requests as bare JSON numbers.
const INT = (v) => `\u0000int:${String(v).replace(/[^0-9-]/g, "")}\u0000`;
const toJson = (body) => JSON.stringify(body).replace(/"\\u0000int:(-?\d+)\\u0000"/g, "$1");
// and read big integers in answers as strings, before JSON.parse can round them
const fromJson = (text) => JSON.parse(text.replace(/([:[,]\s*)(-?\d{16,})(?=\s*[,}\]])/g, '$1"$2"'));

export class SupernoteError extends Error {
  constructor(message, { code, auth = false, verification = false } = {}) {
    super(message);
    this.code = code;
    this.auth = auth;
    this.verification = verification;
  }
}

// error codes that mean "the saved login expired, log in again"
const AUTH_CODES = new Set(["401", "E0712", "E0085"]);

export function supernote({ host = CLOUD, token = "", fetch: f = globalThis.fetch } = {}) {
  const cookies = new Map();
  let accessToken = token;

  function keepCookies(res) {
    const raw = typeof res.headers.getSetCookie === "function" ? res.headers.getSetCookie() : [];
    for (const c of raw) {
      const [pair] = c.split(";");
      const i = pair.indexOf("=");
      if (i > 0) cookies.set(pair.slice(0, i).trim(), pair.slice(i + 1).trim());
    }
  }
  const cookieHeader = () => [...cookies].map(([k, v]) => `${k}=${v}`).join("; ");

  async function csrf() {
    const res = await f(`${host}/api/csrf`, { headers: { "User-Agent": UA, Cookie: cookieHeader() } });
    keepCookies(res);
    await res.text();
    const t = res.headers.get("X-XSRF-TOKEN");
    if (!t) throw new SupernoteError(`Supernote Cloud gave no CSRF token (HTTP ${res.status})`);
    return t;
  }

  async function post(path, body = {}) {
    const xsrf = await csrf();
    const headers = { "Content-Type": "application/json", "User-Agent": UA, Origin: host, Referer: host, "X-XSRF-TOKEN": xsrf, Cookie: cookieHeader() };
    if (accessToken) headers["x-access-token"] = accessToken;
    const res = await f(`${host}${path}`, { method: "POST", headers, body: toJson(body) });
    keepCookies(res);
    const text = await res.text();
    if (res.status === 401 || res.status === 403) throw new SupernoteError(`Supernote Cloud refused ${path} (HTTP ${res.status})`, { auth: true, code: String(res.status) });
    if (!res.ok) throw new SupernoteError(`Supernote Cloud ${path}: HTTP ${res.status}`);
    let data;
    try { data = fromJson(text); } catch { throw new SupernoteError(`Supernote Cloud ${path}: not JSON`); }
    if (data.success === false) {
      const msg = data.errorMsg || data.errorCode || "failed";
      throw new SupernoteError(`Supernote Cloud ${path}: ${msg}`, {
        code: data.errorCode, auth: AUTH_CODES.has(String(data.errorCode)), verification: /verification code/i.test(msg),
      });
    }
    return data;
  }

  return {
    get token() { return accessToken; },

    async login(account, password) {
      accessToken = "";
      await post("/api/user/query/token", {});
      const rc = await post("/api/official/user/query/random/code", { account });
      const res = await post("/api/official/user/account/login/new", {
        account, password: hashPassword(password, rc.randomCode), timestamp: rc.timestamp,
        loginMethod: /^\d+$/.test(account) ? "1" : "2", language: "en", browser: "Chrome142", equipment: 1,
      });
      if (!res.token) throw new SupernoteError("Supernote Cloud login gave no token");
      accessToken = res.token;
      return accessToken;
    },

    // one folder's entries (all pages)
    async list(directoryId) {
      const out = [];
      for (let page = 1; page < 1000; page++) {
        const r = await post("/api/file/list/query", { directoryId: INT(directoryId), order: "time", sequence: "desc", pageNo: page, pageSize: 100 });
        const items = r.userFileVOList || [];
        for (const v of items) {
          out.push({ id: String(v.id), name: v.fileName, folder: v.isFolder === "Y", md5: v.md5 || "", size: v.size || 0, updated: Number(v.updateTime || 0) });
        }
        if (!items.length || page >= (r.pages || 1)) break;
      }
      return out;
    },

    async download(id) {
      const r = await post("/api/file/download/url", { id: INT(id), type: "0" });
      if (!r.url) throw new SupernoteError("Supernote Cloud gave no download link");
      const res = await f(r.url, { headers: { "User-Agent": UA } });
      if (!res.ok) throw new SupernoteError(`download ${id}: HTTP ${res.status}`);
      return { bytes: new Uint8Array(await res.arrayBuffer()), md5: r.md5 || "" };
    },
  };
}

// Every .note under the Nomad's "Note" folder, with its folder path.
export async function listNotes(sn, { top = "Note", maxDepth = 8 } = {}) {
  const root = await sn.list(0);
  const noteDir = root.find((e) => e.folder && e.name.toLowerCase() === top.toLowerCase());
  if (!noteDir) throw new SupernoteError(`no "${top}" folder in Supernote Cloud (found: ${root.map((e) => e.name).join(", ")})`);
  const out = [];
  async function walk(dirId, path, depth) {
    for (const e of await sn.list(dirId)) {
      if (e.folder) { if (depth < maxDepth) await walk(e.id, [...path, e.name], depth + 1); }
      else if (/\.note$/i.test(e.name)) out.push({ ...e, path, title: e.name.replace(/\.note$/i, "") });
    }
  }
  await walk(noteDir.id, [], 0);
  return out;
}
