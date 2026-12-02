// Paper Inbox, as a Google Apps Script project that reads your own Gmail.
//
// Send a PDF or EPUB to you+paper@gmail.com. Every five minutes checkMail()
// finds new mail to that address, checks the sender, and files the attachments
// into the Inbox folder of your reMarkable cloud (or "Folder: title" straight
// into that folder). The tablet syncs them like any other upload.
//
// Script properties (Project Settings → Script properties):
//   ALLOWED_SENDERS  extra addresses allowed to send (your own is always allowed)
//   RM_CODE          one-time code from my.remarkable.com/device/browser/connect;
//                    connectRemarkable() swaps it for RM_DEVICE_TOKEN and deletes it
//   ALIAS            the +alias to watch (default "paper")
//   INBOX_FOLDER     default "Inbox"
//   ARCHIVE          "no" to leave filed mail in the Gmail inbox (default: archive it)
// Kept by the script: RM_DEVICE_TOKEN, READ_KEY, arrivals, refused, progress.
/* global GmailApp, Gmail, PropertiesService, LockService, Session, ScriptApp, ContentService, Logger */
import "./shims.js";
import { register } from "rmapi-js";
import { connect } from "./cloud.js";
import { addressOf, authPassed, DEFAULT_MAX_BYTES, deliver, parseAllowlist, pickFiles } from "./core.js";
import { fetchStats, toBytes, useProxy } from "./shims.js";

const FILED = "Paper/Filed";
const REFUSED = "Paper/Refused";
const GIVE_UP_AFTER = 3 * 24 * 3600 * 1000;
const PROP_LIMIT = 8500; // a script property holds 9 KB

// ---------------------------------------------------------------- storage

const props = () => PropertiesService.getScriptProperties();

function readJson(key, fallback) {
  try {
    const v = props().getProperty(key);
    return v ? JSON.parse(v) : fallback;
  } catch (e) {
    return fallback;
  }
}

// Newest first, trimmed to what one property can hold.
function prependCapped(key, entries) {
  if (!entries.length) return;
  let list = entries.concat(readJson(key, []));
  let text = JSON.stringify(list);
  while (text.length > PROP_LIMIT && list.length > 1) {
    list = list.slice(0, list.length - 1);
    text = JSON.stringify(list);
  }
  props().setProperty(key, text);
}

function refuse(from, reason) {
  Logger.log("refused " + from + ": " + reason);
  prependCapped("refused", [{ at: new Date().toISOString(), from, reason }]);
}

function config() {
  const p = props().getProperties();
  useProxy(p.RM_PROXY_URL || "", p.RM_PROXY_KEY || "");
  const me = String(Session.getEffectiveUser().getEmail() || "").toLowerCase();
  const alias = (p.ALIAS || "paper").trim();
  const allowed = parseAllowlist(p.ALLOWED_SENDERS);
  if (me) allowed.add(me);
  return {
    me,
    address: me.replace("@", "+" + alias + "@"),
    allowed,
    token: p.RM_DEVICE_TOKEN || "",
    inboxName: p.INBOX_FOLDER || "Inbox",
    archive: String(p.ARCHIVE || "yes").toLowerCase() !== "no",
    maxBytes: Number(p.MAX_BYTES) || DEFAULT_MAX_BYTES,
  };
}

function label(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

// ---------------------------------------------------------------- checks

function addressedTo(msg, address) {
  const all = [msg.getTo(), msg.getCc(), msg.getBcc && msg.getBcc()].join(",").toLowerCase();
  return all.indexOf(address) >= 0;
}

// Your own sent mail is trusted (Gmail labels it SENT). Anyone else's must
// carry Google's own verdict that it really came from the From domain.
function verified(msg, from) {
  const meta = Gmail.Users.Messages.get("me", msg.getId(), {
    format: "metadata",
    metadataHeaders: ["Authentication-Results", "ARC-Authentication-Results"],
  });
  if ((meta.labelIds || []).indexOf("SENT") >= 0) return true;
  const headers = ((meta.payload && meta.payload.headers) || []).map((h) => ({ key: h.name, value: h.value }));
  return authPassed(headers, from, "mx.google.com");
}

// ---------------------------------------------------------------- the run

async function handle(msg, cfg, getCloud, progress) {
  const id = msg.getId();
  const from = addressOf(msg.getFrom());
  if (!cfg.allowed.has(from)) {
    refuse(from, "sender is not on the list");
    return "refused";
  }
  if (!verified(msg, from)) {
    refuse(from, "sender could not be verified (no DKIM, SPF or DMARC pass)");
    return "refused";
  }
  const attachments = msg.getAttachments({ includeInlineImages: false }).map((a) => ({
    filename: a.getName(),
    content: toBytes(a.getBytes()),
  }));
  const { files, skipped } = pickFiles(attachments, cfg.maxBytes);
  for (const s of skipped) refuse(from, s.filename + ": " + s.reason);
  if (!files.length) {
    if (!skipped.length) refuse(from, "no PDF or EPUB attached");
    return "refused";
  }

  const name = (msg.getFrom().match(/^\s*"?([^"<]+?)"?\s*</) || [])[1];
  const meta = {
    from,
    fromName: from === cfg.me ? "You" : name || from.split("@")[0],
    subject: msg.getSubject() || "",
    at: msg.getDate().toISOString(),
  };
  const state = progress[id] || { done: 0, first: Date.now() };
  try {
    const cloud = await getCloud();
    const results = await deliver(cloud, { subject: meta.subject, files, done: state.done }, { inboxName: cfg.inboxName });
    prependCapped("arrivals", results.map((r) => ({ ...r, ...meta })));
    delete progress[id];
    return "filed";
  } catch (err) {
    const delivered = err.delivered || [];
    prependCapped("arrivals", delivered.map((r) => ({ ...r, ...meta })));
    state.done = err.done === undefined ? state.done : err.done;
    state.error = String(err && err.message ? err.message : err).slice(0, 200);
    if (Date.now() - state.first > GIVE_UP_AFTER) {
      refuse(from, "reMarkable's cloud kept refusing it for 3 days: " + state.error);
      delete progress[id];
      return "refused";
    }
    progress[id] = state;
    Logger.log("will retry " + id + ": " + state.error);
    return "waiting";
  }
}

export async function checkMail() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return "busy";
  try {
    const cfg = config();
    if (!cfg.token) {
      Logger.log("Not connected to reMarkable yet: set RM_CODE and run connectRemarkable.");
      return "not connected";
    }
    const query = `to:${cfg.address} -label:${FILED.replace("/", "-")} -label:${REFUSED.replace("/", "-")} newer_than:7d`;
    const threads = GmailApp.search(query, 0, 20);
    if (!threads.length) return "nothing new";

    let cloudPromise = null;
    const getCloud = () => (cloudPromise = cloudPromise || connect(cfg.token));
    const progress = readJson("progress", {});
    const seen = readJson("seen", []);
    const filed = label(FILED);
    const refused = label(REFUSED);
    let count = 0;

    for (const thread of threads) {
      let outcome = "skip";
      let waiting = false;
      for (const msg of thread.getMessages()) {
        if (seen.indexOf(msg.getId()) >= 0) continue;
        if (msg.isDraft() || !addressedTo(msg, cfg.address)) {
          seen.push(msg.getId());
          continue;
        }
        const r = await handle(msg, cfg, getCloud, progress);
        if (r === "waiting") {
          waiting = true;
          continue;
        }
        seen.push(msg.getId());
        if (r === "filed") {
          outcome = "filed";
          count++;
        } else if (outcome !== "filed") outcome = "refused";
      }
      if (waiting) continue;
      if (outcome === "filed") {
        thread.addLabel(filed);
        if (cfg.archive) thread.moveToArchive();
      } else if (outcome === "refused") {
        thread.addLabel(refused);
      }
    }
    props().setProperty("progress", JSON.stringify(progress));
    props().setProperty("seen", JSON.stringify(seen.slice(-400)));
    const st = fetchStats();
    Logger.log(`${count} filed; ${st.requests} cloud requests in ${st.batches} batches (largest ${st.largest})`);
    return count + " filed";
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------- setup

export function setup() {
  const cfg = config();
  label(FILED);
  label(REFUSED);
  for (const t of ScriptApp.getProjectTriggers()) {
    if (t.getHandlerFunction() === "checkMail") ScriptApp.deleteTrigger(t);
  }
  ScriptApp.newTrigger("checkMail").timeBased().everyMinutes(5).create();
  if (!props().getProperty("READ_KEY")) props().setProperty("READ_KEY", Utilities.getUuid().replace(/-/g, ""));
  const lines = [
    "Paper Inbox is set up.",
    "Send PDFs and EPUBs to: " + cfg.address,
    "Allowed senders: " + Array.from(cfg.allowed).join(", "),
    cfg.token ? "Connected to reMarkable." : "Next: set RM_CODE in Script properties, then run connectRemarkable.",
  ];
  Logger.log(lines.join("\n"));
  return lines.join("\n");
}

export async function connectRemarkable() {
  config();
  const code = String(props().getProperty("RM_CODE") || "").replace(/\s+/g, "");
  if (code.length !== 8) {
    throw new Error("Put the 8-letter code from my.remarkable.com/device/browser/connect in the RM_CODE script property first.");
  }
  let token;
  try {
    token = await register(code, { deviceDesc: "browser-chrome" });
  } catch (err) {
    // Say what reMarkable answered, not just "couldn't register api".
    const detail = [err.status, err.statusText, String(err.body || "").slice(0, 300)].filter(Boolean).join(" ");
    Logger.log("reMarkable refused the code: " + (detail || err));
    throw new Error(
      "reMarkable refused the code (" + (detail || err.message || err) + "). Codes expire within minutes and work once: " +
        "get a fresh one, put it in RM_CODE, and run connectRemarkable again right away.",
    );
  }
  props().setProperty("RM_DEVICE_TOKEN", token);
  props().deleteProperty("RM_CODE");
  const cloud = await connect(token);
  const folders = await cloud.folders();
  const msg = "Connected to reMarkable (" + folders.length + " folders found). Mail will be checked every 5 minutes.";
  Logger.log(msg);
  return msg;
}

// Run from the editor to check the stored token still reaches reMarkable.
export async function checkConnection() {
  config();
  const token = props().getProperty("RM_DEVICE_TOKEN");
  if (!token) throw new Error("No RM_DEVICE_TOKEN yet.");
  try {
    const cloud = await connect(token);
    const folders = await cloud.folders();
    const msg = "reMarkable answered: " + folders.length + " folders, including " +
      folders.slice(0, 5).map((f) => f.name).join(", ") + ".";
    Logger.log(msg);
    return msg;
  } catch (err) {
    const detail = [err.status, String(err.body || err.message || err).slice(0, 300)].filter(Boolean).join(" ");
    Logger.log("reMarkable refused: " + detail);
    throw new Error("reMarkable refused: " + detail);
  }
}

// GET <web app url>?key=READ_KEY[&since=ISO] -> arrivals for the tablet's tray
export function stats() {
  return fetchStats();
}

export function doGet(e) {
  const params = (e && e.parameter) || {};
  const key = props().getProperty("READ_KEY") || "";
  let body;
  if (!key || params.key !== key) {
    body = { error: "unauthorized" };
  } else {
    let arrivals = readJson("arrivals", []);
    if (params.since) arrivals = arrivals.filter((a) => a.at > params.since);
    body = { arrivals, waiting: Object.keys(readJson("progress", {})).length, refused: readJson("refused", []) };
  }
  return ContentService.createTextOutput(JSON.stringify(body)).setMimeType(ContentService.MimeType.JSON);
}
