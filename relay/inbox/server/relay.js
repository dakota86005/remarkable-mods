// One pass over new mail to the +paper address: same rules as the Apps Script
// version (see ../src/core.js), with the mailbox and cloud passed in so tests
// can use fakes.
//
// mailbox.find(query, skip)    -> [{ id, labels: Set, date?, size?, head?, raw? }],
//                                 leaving out ids skip(id) is true for
//                                 (head = just the From/To/Cc/Delivered-To lines)
// mailbox.fetch(id)            -> the whole message, when find left out raw
// mailbox.label(id, name)      -> add a Gmail label
// mailbox.archive(id)          -> take it out of the inbox
//
// Order matters, so a crash or a dropped connection never files mail twice
// or loses it: progress is saved after each upload, and the outcome is saved
// before Gmail is told (labels are retried on later passes until they stick).
import PostalMime from "postal-mime";
import { addressOf, authPassed, DEFAULT_MAX_BYTES, deliver, parseAllowlist, pickFiles, tidy } from "../src/core.js";
import { studyFiles, wantsStudy, withoutTag } from "./study.js";

export const FILED = "Paper/Filed";
export const REFUSED = "Paper/Refused";
const GIVE_UP_AFTER = 3 * 24 * 3600 * 1000;
// Gmail itself accepts nothing bigger than 50 MB; anything over this is not
// downloaded at all.
export const DEFAULT_MAX_MESSAGE_BYTES = 60 * 1024 * 1024;
const FORGET_UNLABELLED_AFTER = 8 * 24 * 3600 * 1000; // past the search's 7 days
const NESTED = 3; // forwarded-as-attachment mail, how deep to look

export function makeConfig(env) {
  const me = String(env.GMAIL_USER || "").trim().toLowerCase();
  const alias = String(env.ALIAS || "paper").trim().toLowerCase();
  const allowed = parseAllowlist(env.ALLOWED_SENDERS);
  if (me) allowed.add(me);
  return {
    me,
    address: me.replace("@", "+" + alias + "@"),
    allowed,
    inboxName: env.INBOX_FOLDER || "Inbox",
    archive: String(env.ARCHIVE || "yes").toLowerCase() !== "no",
    maxBytes: Number(env.MAX_BYTES) || DEFAULT_MAX_BYTES,
    maxMessageBytes: Number(env.MAX_MESSAGE_BYTES) || DEFAULT_MAX_MESSAGE_BYTES,
  };
}

// Gmail ignores dots in the name and treats googlemail.com as gmail.com, so
// d.akota+paper@googlemail.com reaches the same inbox.
export function sameMailbox(a, b) {
  const canon = (x) => {
    x = String(x || "").trim().toLowerCase();
    const at = x.lastIndexOf("@");
    if (at < 0) return x;
    let [local, domain] = [x.slice(0, at), x.slice(at + 1)];
    if (domain === "googlemail.com") domain = "gmail.com";
    if (domain === "gmail.com") local = local.replace(/\./g, "");
    return local + "@" + domain;
  };
  return canon(a) === canon(b);
}

function addresses(list) {
  return (list || []).flatMap((a) => (a.group ? addresses(a.group) : [String(a.address || "").toLowerCase()]));
}

export function searchQuery(cfg) {
  return `to:${cfg.address} -label:${FILED.replace("/", "-")} -label:${REFUSED.replace("/", "-")} newer_than:7d`;
}

const parse = (raw) => PostalMime.parse(raw, { attachmentEncoding: "arraybuffer" });

// Attachments, with the ones inside forwarded-as-attachment mail (.eml) in
// place of the .eml itself.
async function attachmentsOf(email, depth = 0) {
  const out = [];
  for (const a of email.attachments || []) {
    if (a.mimeType === "message/rfc822" && depth < NESTED) {
      try {
        out.push(...(await attachmentsOf(await parse(a.content), depth + 1)));
        continue;
      } catch {
        /* keep it as it is */
      }
    }
    out.push({ filename: a.filename, content: new Uint8Array(a.content) });
  }
  return out;
}

export async function runOnce({ mailbox, connectCloud, store, cfg, log = () => {}, now = () => Date.now(), shouldStop = () => false, study = studyFiles }) {
  const pending = store.data.unlabelled;
  for (const [id, p] of Object.entries(pending)) if (now() - p.at > FORGET_UNLABELLED_AFTER) delete pending[id];
  const messages = await mailbox.find(searchQuery(cfg), (id) => store.hasSeen(id) && !pending[id]);
  let cloud = null;
  const getCloud = async () => (cloud = cloud || (await connectCloud()));
  let filed = 0;

  // Everything in a refusal comes from the sender, so it is tidied before it
  // is logged, stored or shown on the tablet.
  const refuse = (from, reason) => {
    from = tidy(from, 120);
    reason = tidy(reason, 240);
    log(`refused ${from}: ${reason}`);
    store.prepend("refused", [{ at: new Date(now()).toISOString(), from, reason }]);
  };
  // Tell Gmail. A failure here is retried on the next pass, never refiled.
  const label = async (m, outcome) => {
    try {
      await mailbox.label(m.id, outcome === "filed" ? FILED : REFUSED);
      if (outcome === "filed" && cfg.archive) await mailbox.archive(m.id);
      delete pending[m.id];
    } catch (err) {
      log(`could not label ${m.id} (will retry): ${err && err.message ? err.message : err}`);
    }
  };
  const done = async (m, outcome) => {
    store.markSeen(m.id);
    delete store.data.progress[m.id];
    pending[m.id] = { outcome, at: now() };
    store.save();
    await label(m, outcome);
  };
  const addressedToMe = (email) =>
    addresses(email.to)
      .concat(addresses(email.cc), addresses(email.deliveredTo ? [{ address: email.deliveredTo }] : []))
      .some((a) => sameMailbox(a, cfg.address));

  for (const m of messages) {
    if (shouldStop()) break;
    if (pending[m.id]) {
      await label(m, pending[m.id].outcome);
      continue;
    }
    if (store.hasSeen(m.id)) continue;

    // First look only at who it is from and to. Strangers and oversized mail
    // are turned away here, before the body is ever downloaded, so nobody can
    // fill the server's memory by mailing large files at the address.
    let head = null;
    if (!m.raw && m.head && m.head.length) {
      try {
        head = await PostalMime.parse(m.head);
      } catch {
        head = null; // the whole message is read (and refused if unreadable) below
      }
    }
    if (!m.raw && m.size > cfg.maxMessageBytes) {
      // not ours: left alone, and not noted again on every pass
      if (head && !addressedToMe(head)) continue;
      refuse(head ? addressOf(head.from) : "(unread)", "message too large");
      await done(m, "refused");
      continue;
    }
    if (head) {
      if (!addressedToMe(head)) continue; // not ours; costs only the address lines each pass
      const sender = addressOf(head.from);
      if (!cfg.allowed.has(sender)) {
        refuse(sender, "sender is not on the list");
        await done(m, "refused");
        continue;
      }
    }

    // The checks are repeated on the whole message: it is what gets filed.
    // A failed download (dropped connection) ends the check and is tried
    // again; only a message that downloads but can't be parsed is refused.
    const raw = m.raw || (await mailbox.fetch(m.id));
    let email;
    try {
      email = await parse(raw);
    } catch (err) {
      refuse("", "the message could not be read: " + String(err && err.message ? err.message : err).slice(0, 100));
      await done(m, "refused");
      continue;
    }
    if (!addressedToMe(email)) {
      store.markSeen(m.id);
      continue;
    }
    const from = addressOf(email.from);
    if (!cfg.allowed.has(from)) {
      refuse(from, "sender is not on the list");
      await done(m, "refused");
      continue;
    }
    const mine = m.labels.has("\\Sent");
    if (!mine && !authPassed(email.headers, from, "mx.google.com")) {
      refuse(from, "sender could not be verified (no DKIM, SPF or DMARC pass)");
      await done(m, "refused");
      continue;
    }
    const retrying = Boolean(store.data.progress[m.id]);
    const { files, skipped } = pickFiles(await attachmentsOf(email), cfg.maxBytes);
    // a retry sees the same skipped files again; they were noted the first time
    if (!retrying) for (const s of skipped) refuse(from, `${s.filename}: ${s.reason}`);
    if (!files.length) {
      if (!skipped.length) refuse(from, "no PDF or EPUB attached");
      await done(m, "refused");
      continue;
    }

    const sent = m.date ? Date.parse(m.date) : email.date ? Date.parse(email.date) : NaN;
    const meta = {
      from,
      fromName: from === cfg.me ? "You" : tidy((email.from && email.from.name) || from.split("@")[0], 80),
      subject: tidy(email.subject || "", 300),
      at: new Date(Number.isFinite(sent) ? sent : now()).toISOString(),
    };
    const state = store.data.progress[m.id] || { done: 0, first: now() };
    try {
      // Each upload is recorded as soon as it goes through, so a crash
      // before the next one never sends it again.
      const onDelivered = (r, n) => {
        store.prepend("arrivals", [{ ...r, ...meta, filedAt: new Date(now()).toISOString() }]);
        state.done = n;
        store.data.progress[m.id] = state;
        store.save();
      };
      // "#study" in the subject: PDFs become Study PDFs (note margin) first
      const studying = wantsStudy(meta.subject);
      const sendFiles = studying ? await study(files, { log }) : files;
      const subject = studying ? withoutTag(meta.subject) : meta.subject;
      await deliver(await getCloud(), { subject, files: sendFiles, done: state.done }, { inboxName: cfg.inboxName, onDelivered });
    } catch (err) {
      state.error = tidy(err && err.message ? err.message : err, 200);
      if (now() - state.first > GIVE_UP_AFTER) {
        refuse(from, "reMarkable's cloud kept refusing it for 3 days: " + state.error);
        await done(m, "refused");
      } else {
        store.data.progress[m.id] = state;
        store.save();
        cloud = null;
        log(`will retry ${m.id}: ${state.error}`);
      }
      continue;
    }
    filed++;
    await done(m, "filed");
  }
  store.save();
  return filed;
}
