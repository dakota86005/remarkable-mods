// The pass-through proxy Worker, with fetch stubbed out.
import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../proxy/worker.js";

function withFetch(fn) {
  const calls = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response("ok", { status: 200 });
  };
  return fn(calls).finally(() => (globalThis.fetch = real));
}

const env = { PROXY_KEY: "k" };

test("needs the key", async () => {
  const r = await worker.fetch(new Request("https://p.dev/eu.tectonic.remarkable.com/sync/v3/root"), env);
  assert.equal(r.status, 403);
  const r2 = await worker.fetch(new Request("https://p.dev/eu.tectonic.remarkable.com/x", { headers: { "x-paper-key": "nope" } }), env);
  assert.equal(r2.status, 403);
  assert.equal((await worker.fetch(new Request("https://p.dev/x", { headers: { "x-paper-key": "k" } }), {})).status, 403);
});

test("only reMarkable's hosts", async () => {
  await withFetch(async (calls) => {
    const r = await worker.fetch(new Request("https://p.dev/evil.example/steal", { headers: { "x-paper-key": "k" } }), env);
    assert.equal(r.status, 404);
    assert.equal(calls.length, 0);
  });
});

test("forwards path, query, method, body and headers, minus the hop's own", async () => {
  await withFetch(async (calls) => {
    const req = new Request("https://p.dev/internal.cloud.remarkable.com/doc/v2/files?x=1", {
      method: "POST",
      headers: { "x-paper-key": "k", authorization: "Bearer s", "rm-meta": "abc", "user-agent": "Google-Apps-Script", "cf-connecting-ip": "1.2.3.4" },
      body: "PDF",
    });
    const r = await worker.fetch(req, env);
    assert.equal(r.status, 200);
    const { url, init } = calls[0];
    assert.equal(url, "https://internal.cloud.remarkable.com/doc/v2/files?x=1");
    assert.equal(init.method, "POST");
    assert.equal(init.headers.get("authorization"), "Bearer s");
    assert.equal(init.headers.get("rm-meta"), "abc");
    assert.equal(init.headers.get("x-paper-key"), null);
    assert.equal(init.headers.get("cf-connecting-ip"), null);
    assert.equal(init.headers.get("user-agent"), "paper-inbox/1.0");
    assert.equal(await new Response(init.body).text(), "PDF");
  });
});
