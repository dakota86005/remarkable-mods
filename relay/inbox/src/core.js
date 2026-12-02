// Pure logic for the Inbox relay: who may send, which files count, and
// where each file goes. Nothing here touches the network or Cloudflare, so the
// tests drive it with rmapi-js's in-memory cloud.

export const MAX_FILES = 10;
export const DEFAULT_MAX_BYTES = 25 * 1024 * 1024;
export const MAX_NAME = 120;

// ---------------------------------------------------------------- senders

/** "Mom <mom@example.com>" or a postal-mime address -> "mom@example.com" */
export function addressOf(from) {
  if (!from) return "";
  if (typeof from === "object") return String(from.address || "").trim().toLowerCase();
  const m = String(from).match(/<([^>]+)>/);
  return (m ? m[1] : String(from)).trim().toLowerCase();
}

export function domainOf(address) {
  const at = address.lastIndexOf("@");
  return at < 0 ? "" : address.slice(at + 1);
}

/** "a@x.com, b@y.com" -> Set */
export function parseAllowlist(text) {
  return new Set(
    String(text || "")
      .split(/[\s,;]+/)
      .map((s) => s.trim().toLowerCase())
      .filter((s) => s.includes("@")),
  );
}

// A domain is aligned with the From domain when it is the same domain or the
// From domain sits under it (relaxed alignment, as DMARC does).
function aligned(d, fromDomain) {
  d = (d || "").toLowerCase().replace(/[>;\s].*$/, "");
  return d !== "" && (d === fromDomain || fromDomain.endsWith("." + d));
}

/**
 * Whether the receiving server says the message really comes from the From
 * domain: dmarc=pass, or an aligned dkim=pass or spf=pass.
 *
 * Only the FIRST Authentication-Results header counts, and only when it is
 * stamped with `authservId`. Mail servers add their verdict at the very top of
 * a message, so the first one is Gmail's own; anything further down (including
 * every ARC-Authentication-Results line) arrived with the message and a sender
 * can write whatever they like there, "mx.google.com" included.
 *
 * `headers` is postal-mime's [{key, value}] list, in message order.
 */
export function authPassed(headers, fromAddress, authservId) {
  const fromDomain = domainOf(fromAddress);
  if (!fromDomain) return false;
  const want = String(authservId || "").toLowerCase();
  if (!want) return false;
  const first = (headers || []).find((h) => String(h.key || "").toLowerCase() === "authentication-results");
  if (!first) return false;
  const parts = String(first.value || "")
    .replace(/\s+/g, " ")
    .split(";")
    .map((s) => s.trim());
  const server = (parts.shift() || "").split(/\s+/)[0].toLowerCase();
  if (server !== want) return false;
  for (const p of parts) {
    const method = p.match(/^(dmarc|dkim|spf)=(\w+)/i);
    if (!method || method[2].toLowerCase() !== "pass") continue;
    const kind = method[1].toLowerCase();
    if (kind === "dmarc") {
      const hf = p.match(/header\.from=(\S+)/i);
      if (hf && aligned(hf[1], fromDomain)) return true;
    } else if (kind === "dkim") {
      const d = p.match(/header\.d=(\S+)/i) || p.match(/header\.i=@?(\S+)/i);
      if (d && aligned(d[1], fromDomain)) return true;
    } else {
      const mf = p.match(/smtp\.mailfrom=(\S+)/i);
      if (mf && aligned(domainOf(mf[1].replace(/^.*@/, "x@")), fromDomain)) return true;
    }
  }
  return false;
}

/** Text from a stranger made safe to log, store and show: no control characters, capped. */
export function tidy(text, max = 200) {
  const s = String(text == null ? "" : text)
    .replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return s.length > max ? s.slice(0, max - 1).trimEnd() + "\u2026" : s;
}

// ---------------------------------------------------------------- files

function bytesOf(content) {
  if (content instanceof Uint8Array) return content;
  if (content instanceof ArrayBuffer) return new Uint8Array(content);
  if (typeof content === "string") return new TextEncoder().encode(content);
  return new Uint8Array(0);
}

function ascii(bytes, start, length) {
  let s = "";
  for (let i = start; i < Math.min(bytes.length, start + length); i++) s += String.fromCharCode(bytes[i]);
  return s;
}

/** "pdf", "epub" or null, from the bytes themselves (never the file name) */
export function kindOf(content) {
  const b = bytesOf(content);
  if (ascii(b, 0, 1024).includes("%PDF-")) return "pdf";
  // An EPUB is a zip whose first entry is an uncompressed "mimetype" file.
  if (ascii(b, 0, 4) === "PK\x03\x04" && ascii(b, 30, 28) === "mimetypeapplication/epub+zip") return "epub";
  return null;
}

/**
 * The attachments worth keeping, with their kind, in the order sent.
 * Returns { files: [{filename, kind, bytes}], skipped: [{filename, reason}] }.
 */
export function pickFiles(attachments, maxBytes = DEFAULT_MAX_BYTES) {
  const files = [];
  const skipped = [];
  for (const a of attachments || []) {
    const filename = a.filename || "";
    const bytes = bytesOf(a.content);
    const kind = kindOf(bytes);
    if (!kind) {
      // inline images, signatures and the like are expected; only note named files
      if (filename) skipped.push({ filename, reason: "not a PDF or EPUB" });
      continue;
    }
    if (bytes.length > maxBytes) {
      skipped.push({ filename, reason: "too large" });
      continue;
    }
    if (files.length >= MAX_FILES) {
      skipped.push({ filename, reason: "more than " + MAX_FILES + " files" });
      continue;
    }
    files.push({ filename, kind, bytes });
  }
  return { files, skipped };
}

// ---------------------------------------------------------------- names

export function stem(filename) {
  const base = String(filename || "").replace(/^.*[\\/]/, "");
  const s = tidy(base.replace(/\.(pdf|epub)$/i, ""), MAX_NAME);
  return s || "Untitled";
}

/** Subject without reply/forward prefixes or "[tags]" mail lists add. */
export function cleanSubject(subject) {
  let s = String(subject || "").replace(/\s+/g, " ").trim();
  for (;;) {
    const next = s.replace(/^(re|fwd?|fw|aw|wg)\s*:\s*/i, "").replace(/^\[[^\]]{1,40}\]\s*/, "").trim();
    if (next === s) return s;
    s = next;
  }
}

/**
 * Split "Recipes: Grandma's tamales" into a folder hint and a title.
 * The hint is only a hint: it is used when a folder of that name exists.
 */
export function splitSubject(subject) {
  const s = cleanSubject(subject);
  const m = s.match(/^([^:]{1,60}):\s*(.*)$/);
  if (!m) return { hint: "", title: s, whole: s };
  return { hint: m[1].trim(), title: m[2].trim(), whole: s };
}

/**
 * The name each file gets. One file takes the subject (or, after a folder
 * hint that matched, the rest of it); several files keep their own names.
 */
export function namesFor(files, title) {
  if (files.length === 1) return [tidy(title, MAX_NAME) || stem(files[0].filename)];
  return files.map((f) => stem(f.filename));
}

// ---------------------------------------------------------------- folders
//
// `cloud` is a small adapter (see cloud.js; the tests use a fake one):
//   folders()                       -> [{id, name, parent}] live folders
//   createFolder(name)              -> id of a new folder at the top level
//   put(name, kind, bytes, folder)  -> id of the new document

function depth(folder, byId) {
  let d = 0;
  for (let f = folder; f && f.parent && d < 50; f = byId.get(f.parent)) d++;
  return d;
}

/** The folder named `name` (any case), the shallowest one if several. */
export function findFolder(folders, name) {
  const want = String(name || "").trim().toLowerCase();
  if (!want) return null;
  const byId = new Map(folders.map((f) => [f.id, f]));
  const hits = folders.filter((f) => String(f.name).trim().toLowerCase() === want);
  hits.sort((a, b) => depth(a, byId) - depth(b, byId));
  return hits[0] || null;
}

/** The Inbox folder at the top of My files, made if it is missing. */
export async function inboxFolder(cloud, folders, name) {
  const want = String(name).trim().toLowerCase();
  const top = folders.find((f) => !f.parent && String(f.name).trim().toLowerCase() === want);
  if (top) return top;
  const made = { id: await cloud.createFolder(name), name, parent: "" };
  folders.push(made);
  return made;
}

// ---------------------------------------------------------------- delivery

/**
 * Put one email's files into the account.
 * `mail` = { subject, files: [{filename, kind, bytes}], done? }.
 * `onDelivered(result, done)`, if given, is awaited after each file goes
 * through, so a caller can record progress before the next upload starts.
 * Returns [{doc, name, folder, folderId}] for the arrivals list.
 */
export async function deliver(cloud, mail, { inboxName = "Inbox", onDelivered } = {}) {
  const folders = (await cloud.folders()).slice();
  const { hint, title, whole } = splitSubject(mail.subject);
  let target = hint ? findFolder(folders, hint) : null;
  if (target && String(target.name).toLowerCase() === inboxName.toLowerCase()) target = null;
  const usedTitle = target ? title : whole;
  if (!target) target = await inboxFolder(cloud, folders, inboxName);
  const names = namesFor(mail.files, usedTitle);
  const out = [];
  // `done` counts files a failed earlier try already delivered, so a retry
  // never makes a second copy of them.
  for (let i = mail.done || 0; i < mail.files.length; i++) {
    const f = mail.files[i];
    let doc;
    try {
      doc = await cloud.put(names[i], f.kind, f.bytes, target.id);
    } catch (err) {
      err.delivered = out;
      err.done = i;
      throw err;
    }
    const result = { doc, name: names[i], folder: target.name, folderId: target.id };
    out.push(result);
    if (onDelivered) await onDelivered(result, i + 1);
  }
  return out;
}
