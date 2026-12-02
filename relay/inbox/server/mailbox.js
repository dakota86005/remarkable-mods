// Gmail over IMAP (imapflow), with Gmail's own extensions: X-GM-RAW search,
// X-GM-LABELS, and X-GM-MSGID as the stable message id.
import { ImapFlow } from "imapflow";

const PER_CHECK = 25;
const CLOSE_WAIT = 10 * 1000;

function newClient({ user, password }, options = {}) {
  const client = new ImapFlow({
    host: "imap.gmail.com",
    port: 993,
    secure: true,
    tls: { minVersion: "TLSv1.2" },
    auth: { user, pass: password },
    logger: false,
    ...options,
  });
  // A dropped connection is reported here as well as through the call that
  // was waiting on it; without a listener Node would stop the whole service.
  client.on("error", () => {});
  return client;
}

// One short-lived connection per check: open, search, label, close. A long
// lived connection that also IDLEs can leave a search waiting forever.
export function gmail({ user, password }) {
  const client = newClient({ user, password });
  let lock = null;
  let byId = new Map();
  const uidOf = (id) => {
    const uid = byId.get(id);
    if (uid === undefined) throw new Error(`message ${id} was not in this check's search`);
    return String(uid);
  };

  return {
    client,
    async open() {
      await client.connect();
      lock = await client.getMailboxLock("INBOX");
    },
    async close() {
      try {
        if (lock) lock.release();
        lock = null;
        // a half-dead connection can sit on LOGOUT; don't let it hold up the next check
        await Promise.race([client.logout(), new Promise((r) => setTimeout(r, CLOSE_WAIT).unref())]);
      } catch {
        /* already gone */
      }
      this.abort();
    },
    // Ids, labels, dates and sizes first: the oldest PER_CHECK messages skip()
    // doesn't rule out. Sources are fetched one at a time with fetch(), so a
    // pile of big attachments never sits in memory at once.
    async find(query, skip = () => false) {
      const uids = (await client.search({ gmraw: query }, { uid: true })) || [];
      const out = [];
      if (uids.length) {
        for await (const msg of client.fetch(uids, { uid: true, emailId: true, labels: true, internalDate: true, size: true }, { uid: true })) {
          const id = String(msg.emailId || msg.uid);
          out.push({
            id,
            uid: msg.uid,
            labels: msg.labels || new Set(),
            date: msg.internalDate ? new Date(msg.internalDate).toISOString() : undefined,
            size: Number(msg.size) || 0,
          });
        }
      }
      out.sort((a, b) => a.uid - b.uid);
      const picked = out.filter((m) => !skip(m.id)).slice(0, PER_CHECK);
      byId = new Map(picked.map((m) => [m.id, m.uid]));
      // Then just the address lines of those, so the relay can turn away
      // strangers and oversized mail before any body is downloaded.
      if (picked.length) {
        const heads = new Map();
        for await (const msg of client.fetch(
          picked.map((m) => m.uid),
          { uid: true, headers: ["from", "to", "cc", "delivered-to"] },
          { uid: true },
        )) {
          heads.set(msg.uid, new Uint8Array(msg.headers || []));
        }
        for (const m of picked) m.head = heads.get(m.uid) || new Uint8Array();
      }
      return picked;
    },
    async fetch(id) {
      const msg = await client.fetchOne(uidOf(id), { uid: true, source: true }, { uid: true });
      if (!msg || !msg.source) throw new Error(`message ${id} has gone from the inbox`);
      return new Uint8Array(msg.source);
    },
    async label(id, name) {
      await client.messageFlagsAdd(uidOf(id), [name], { uid: true, useLabels: true });
    },
    async archive(id) {
      await client.messageFlagsRemove(uidOf(id), ["\\Inbox"], { uid: true, useLabels: true });
    },
    abort() {
      try {
        client.close();
      } catch {
        /* already gone */
      }
    },
  };
}

// A separate connection that only waits (IDLE) for new mail in the inbox and
// calls onNew. Resolves when Gmail drops it. IDLE is renewed every 10 minutes
// (Gmail ends one after about 30), which also shows a silently dead link.
export async function watch({ user, password }, onNew) {
  const client = newClient({ user, password }, { maxIdleTime: 10 * 60 * 1000 });
  const closed = new Promise((resolve) => {
    client.once("close", resolve);
    client.once("error", resolve);
  });
  try {
    await client.connect();
    await client.mailboxOpen("INBOX", { readOnly: true });
  } catch (err) {
    try {
      client.close();
    } catch {
      /* already gone */
    }
    throw err;
  }
  client.on("exists", () => onNew());
  await closed;
  try {
    client.close();
  } catch {
    /* already gone */
  }
}
