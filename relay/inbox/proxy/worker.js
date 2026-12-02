// Paper Inbox proxy: a pass-through for reMarkable's cloud, for when the mail
// script runs somewhere reMarkable refuses (it answers Google's script servers
// with a bare 403). Only the three reMarkable hosts, only with the shared key.
//
//   https://<this worker>/<reMarkable host>/<path>   header x-paper-key: PROXY_KEY
//
// Secret: PROXY_KEY (npm run proxy sets it). Nothing is logged or stored.
const HOSTS = new Set([
  "webapp-prod.cloud.remarkable.engineering",
  "eu.tectonic.remarkable.com",
  "internal.cloud.remarkable.com",
]);

// Headers that describe the hop to this worker, not the request itself.
const DROP = /^(host|x-paper-key|cf-.*|x-forwarded-.*|x-real-ip|forwarded|user-agent|x-google-.*)$/i;

async function sameSecret(a, b) {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(a)),
    crypto.subtle.digest("SHA-256", enc.encode(b)),
  ]);
  const p = new Uint8Array(x);
  const q = new Uint8Array(y);
  let diff = 0;
  for (let i = 0; i < p.length; i++) diff |= p[i] ^ q[i];
  return diff === 0;
}

export default {
  async fetch(request, env) {
    const key = request.headers.get("x-paper-key") || "";
    if (!env.PROXY_KEY || !key || !(await sameSecret(key, env.PROXY_KEY))) {
      return new Response("forbidden\n", { status: 403 });
    }
    const url = new URL(request.url);
    const [, host, ...rest] = url.pathname.split("/");
    if (!HOSTS.has(host)) return new Response("not a reMarkable host\n", { status: 404 });

    const headers = new Headers();
    request.headers.forEach((value, name) => {
      if (!DROP.test(name)) headers.set(name, value);
    });
    headers.set("user-agent", "paper-inbox/1.0");
    const hasBody = request.method !== "GET" && request.method !== "HEAD";
    return fetch(`https://${host}/${rest.join("/")}${url.search}`, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      redirect: "manual",
    });
  },
};
