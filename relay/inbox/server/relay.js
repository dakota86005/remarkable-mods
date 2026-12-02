// One pass over new mail to the +paper address: same rules as the Apps Script
// version (see ../src/core.js), with the mailbox and cloud passed in so tests
// can use fakes.
//
// mailbox.find()               -> [{ id, labels: Set, raw: Uint8Array }]
// mailbox.label(id, name)      -> add a Gmail label
// mailbox.archive(id)          -> take it out of the inbox
import PostalMime from "postal-mime";
import { addressOf, authPassed, DEFAULT_MAX_BYTES, deliver, parseAllowlist, pickFiles } from "../src/core.js";

export const FILED = "Paper/Filed";
export const REFUSED = "Paper/Refused";
const GIVE_UP_AFTER = 3 * 24 * 3600 * 1000;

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

  const refuse = (from, reason) => {
    log(`refused ${from}: ${reason}`);
    store.prepend("refused", [{ at: new Date(now()).toISOString(), from, reason }]);
  };

  for (const m of messages) {
    if (store.hasSeen(m.id)) continue;
    const email = await PostalMime.parse(m.raw, { attachmentEncoding: "arraybuffer" });
    const to = addresses(email.to).concat(addresses(email.cc), addresses(email.deliveredTo ? [{ address: email.deliveredTo }] : []));
    if (!to.includes(cfg.address)) {
      store.markSeen(m.id);
      continue;
    }
    const from = addressOf(email.from);
    const done = async (outcome) => {
      store.markSeen(m.id);
      delete store.data.progress[m.id];
      await mailbox.label(m.id, outcome === "filed" ? FILED : REFUSED);
      if (outcome === "filed" && cfg.archive) await mailbox.archive(m.id);
    };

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
      fromName: from === cfg.me ? "You" : (email.from && email.from.name) || from.split("@")[0],
      subject: email.subject || "",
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
      state.error = String(err && err.message ? err.message : err).slice(0, 200);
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
