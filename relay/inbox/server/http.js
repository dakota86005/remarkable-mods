// GET /arrivals (Authorization: Bearer READ_KEY) -> what arrived, for the tablet.
import { createServer } from "node:http";
import { createHash, timingSafeEqual } from "node:crypto";

const digest = (s) => createHash("sha256").update(String(s)).digest();

export function makeServer({ store, readKey }) {
  return createServer((req, res) => {
    const send = (status, body) => {
      res.writeHead(status, { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" });
      res.end(JSON.stringify(body));
    };
    let url;
    try {
      url = new URL(req.url, "http://localhost");
    } catch {
      return send(400, { error: "bad request" }); // an unparsable path must not stop the service
    }
    if (req.method !== "GET") return send(405, { error: "method" });
    if (url.pathname === "/health") return send(200, { ok: true });
    if (url.pathname !== "/arrivals") return send(404, { error: "not found" });
    const auth = String(req.headers.authorization || "");
    const given = auth.startsWith("Bearer ") ? auth.slice(7) : "";
    if (!readKey || !given || !timingSafeEqual(digest(given), digest(readKey))) return send(401, { error: "unauthorized" });
    const since = url.searchParams.get("since") || "";
    // `since` compares with when the relay filed it: `at` is when Gmail got the
    // mail, which can be long before a retry finally gets it through.
    const arrivals = store.data.arrivals.filter((a) => !since || (a.filedAt || a.at) > since);
    send(200, { arrivals, waiting: Object.keys(store.data.progress).length, refused: store.data.refused });
  });
}
