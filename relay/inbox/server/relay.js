// One pass over new mail to the +paper address: same rules as the Apps Script
// version (see ../src/core.js), with the mailbox and cloud passed in so tests
// can use fakes.
//
// mailbox.find()               -> [{ id, labels: Set, size, head: Uint8Array }]
//                                 (head = just the From/To/Cc/Delivered-To lines)
// mailbox.fetch(id)            -> the whole message, Uint8Array
// mailbox.label(id, name)      -> add a Gmail label
// mailbox.archive(id)          -> take it out of the inbox
import PostalMime from "postal-mime";
import { addressOf, authPassed, DEFAULT_MAX_BYTES, deliver, parseAllowlist, pickFiles, tidy } from "../src/core.js";

export const FILED = "Paper/Filed";
export const REFUSED = "Paper/Refused";
const GIVE_UP_AFTER = 3 * 24 * 3600 * 1000;
// Gmail itself accepts nothing bigger than 50 MB; anything over this is not
// downloaded at all.
export const DEFAULT_MAX_MESSAGE_BYTES = 60 * 1024 * 1024;

export function makeConfig(env) {
  const me = String(env.GMAIL_USER || "").trim().toLowerCase();
  const alias = (env.ALIAS || "paper").trim();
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

function addresses(list) {
  return (list || []).flatMap((a) => (a.group ? addresses(a.group) : [String(a.address || "").toLowerCase()]));
}

export function searchQuery(cfg) {
  return `to:${cfg.address} -label:${FILED.replace("/", "-")} -label:${REFUSED.replace("/", "-")} newer_than:7d`;
}

export async function runOnce({ mailbox, connectCloud, store, cfg, log = () => {}, now = () => Date.now() }) {
  const messages = await mailbox.find(searchQuery(cfg));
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
  const addressedToMe = (email) =>
    addresses(email.to)
      .concat(addresses(email.cc), addresses(email.deliveredTo ? [{ address: email.deliveredTo }] : []))
      .includes(cfg.address);

  for (const m of messages) {
    if (store.hasSeen(m.id)) continue;
    const done = async (outcome) => {
      store.markSeen(m.id);
      delete store.data.progress[m.id];
      await mailbox.label(m.id, outcome === "filed" ? FILED : REFUSED);
      if (outcome === "filed" && cfg.archive) await mailbox.archive(m.id);
    };

    // First look only at who it is from and to. Strangers and oversized mail
    // are turned away here, before the body is ever downloaded, so nobody can
    // fill the server's memory by mailing large files at the address.
    let email = m.raw || !(m.head && m.head.length) ? null : await PostalMime.parse(m.head);
    if (!m.raw && m.size > cfg.maxMessageBytes) {
      refuse(email ? addressOf(email.from) : "(unread)", "message too large");
      if (!email || addressedToMe(email)) await done("refused");
      else store.markSeen(m.id);
      continue;
    }
    if (email) {
      if (!addressedToMe(email)) {
        store.markSeen(m.id);
        continue;
      }
      const sender = addressOf(email.from);
      if (!cfg.allowed.has(sender)) {
        refuse(sender, "sender is not on the list");
        await done("refused");
        continue;
      }
    }

    // The checks are repeated on the whole message: it is what gets filed.
    email = await PostalMime.parse(m.raw || (await mailbox.fetch(m.id)), { attachmentEncoding: "arraybuffer" });
    if (!addressedToMe(email)) {
      store.markSeen(m.id);
      continue;
    }
    const from = addressOf(email.from);
    if (!cfg.allowed.has(from)) {
      refuse(from, "sender is not on the list");
      await done("refused");
      continue;
    }
    const mine = m.labels.has("\\Sent");
    if (!mine && !authPassed(email.headers, from, "mx.google.com")) {
      refuse(from, "sender could not be verified (no DKIM, SPF or DMARC pass)");
      await done("refused");
      continue;
    }
    const { files, skipped } = pickFiles(
      (email.attachments || []).map((a) => ({ filename: a.filename, content: new Uint8Array(a.content) })),
      cfg.maxBytes,
    );
    for (const s of skipped) refuse(from, `${s.filename}: ${s.reason}`);
    if (!files.length) {
      if (!skipped.length) refuse(from, "no PDF or EPUB attached");
      await done("refused");
      continue;
    }

    const meta = {
      from,
      fromName: from === cfg.me ? "You" : tidy((email.from && email.from.name) || from.split("@")[0], 80),
      subject: tidy(email.subject || "", 300),
      at: new Date(email.date ? Date.parse(email.date) || now() : now()).toISOString(),
    };
    const state = store.data.progress[m.id] || { done: 0, first: now() };
    try {
      const results = await deliver(await getCloud(), { subject: meta.subject, files, done: state.done }, { inboxName: cfg.inboxName });
      store.prepend("arrivals", results.map((r) => ({ ...r, ...meta })));
      filed++;
      await done("filed");
    } catch (err) {
      store.prepend("arrivals", (err.delivered || []).map((r) => ({ ...r, ...meta })));
      state.done = err.done === undefined ? state.done : err.done;
      state.error = tidy(err && err.message ? err.message : err, 200);
      if (now() - state.first > GIVE_UP_AFTER) {
        refuse(from, "reMarkable's cloud kept refusing it for 3 days: " + state.error);
        await done("refused");
      } else {
        store.data.progress[m.id] = state;
        cloud = null;
        log(`will retry ${m.id}: ${state.error}`);
      }
    } finally {
      store.save();
    }
  }
  store.save();
  return filed;
}
