// Gmail over IMAP (imapflow), with Gmail's own extensions: X-GM-RAW search,
// X-GM-LABELS, and X-GM-MSGID as the stable message id.
import { ImapFlow } from "imapflow";

function newClient({ user, password }) {
  const client = new ImapFlow({
    host: "imap.gmail.com",
    port: 993,
    secure: true,
    tls: { minVersion: "TLSv1.2" },
    auth: { user, pass: password },
    logger: false,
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

  return {
    client,
    async open() {
      await client.connect();
      lock = await client.getMailboxLock("INBOX");
    },
    async close() {
      try {
        if (lock) lock.release();
        await client.logout();
      } catch {
        /* already gone */
      }
    },
    async find(query) {
      const uids = (await client.search({ gmraw: query }, { uid: true })) || [];
      const out = [];
      // Only the address lines and the size here; fetch() gets the rest, one
      // message at a time, once the relay has decided it wants it.
      for (const uid of uids.slice(-25)) {
        const msg = await client.fetchOne(
          String(uid),
          { uid: true, emailId: true, labels: true, size: true, headers: ["from", "to", "cc", "delivered-to"] },
          { uid: true },
        );
        if (!msg) continue;
        out.push({
          id: String(msg.emailId || uid),
          uid,
          labels: msg.labels || new Set(),
          size: Number(msg.size) || 0,
          head: new Uint8Array(msg.headers || []),
        });
      }
      this.byId = new Map(out.map((m) => [m.id, m.uid]));
      return out;
    },
    async fetch(id) {
      const uid = this.byId.get(id);
      const msg = await client.fetchOne(String(uid), { uid: true, source: true }, { uid: true });
      if (!msg || !msg.source) throw new Error("message could not be read");
      return new Uint8Array(msg.source);
    },
    async label(id, name) {
      const uid = this.byId.get(id);
      await client.messageFlagsAdd(String(uid), [name], { uid: true, useLabels: true });
    },
    async archive(id) {
      const uid = this.byId.get(id);
      await client.messageFlagsRemove(String(uid), ["\\Inbox"], { uid: true, useLabels: true });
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
// calls onNew. Resolves when Gmail drops it.
export async function watch({ user, password }, onNew) {
  const client = newClient({ user, password });
  await client.connect();
  await client.mailboxOpen("INBOX", { readOnly: true });
  client.on("exists", () => onNew());
  await new Promise((resolve) => {
    client.once("close", resolve);
    client.once("error", resolve);
  });
  try {
    client.close();
  } catch {
    /* already gone */
  }
}
