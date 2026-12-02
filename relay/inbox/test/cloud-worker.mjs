// Runs rmapi-js's in-memory reMarkable cloud on its own thread, so the Apps
// Script emulator can call it synchronously, as UrlFetchApp does.
import { workerData } from "node:worker_threads";
import { FakeCloud, testHosts } from "rmapi-js-testing/testing";

const { port, flag } = workerData;
const signal = new Int32Array(flag);
const cloud = new FakeCloud();
const hosts = testHosts();
const REAL = {
  "https://webapp-prod.cloud.remarkable.engineering": hosts.authHost,
  "https://eu.tectonic.remarkable.com": hosts.rawHost,
  "https://internal.cloud.remarkable.com": hosts.uploadHost,
};

async function run(msg) {
  switch (msg.type) {
    case "fetch": {
      let url = msg.url;
      for (const [real, test] of Object.entries(REAL)) if (url.startsWith(real)) url = test + url.slice(real.length);
      const init = { method: msg.method, headers: msg.headers };
      if (msg.body) init.body = new Uint8Array(msg.body);
      const resp = await cloud.fetch(url, init);
      const headers = {};
      resp.headers.forEach((v, k) => (headers[k] = v));
      return { status: resp.status, headers, body: new Uint8Array(await resp.arrayBuffer()) };
    }
    case "deviceToken":
      return cloud.deviceToken;
    case "folder": {
      const id = cloud.newItemId();
      cloud.seeding().folder(id, msg.name, msg.parent || "").put();
      return id;
    }
    case "items":
      return cloud.items().map((i) => ({ id: i.id, kind: i.kind, name: i.name, parent: i.parent, deleted: i.deleted }));
    case "serverErrors":
      cloud.serverErrors(msg.n);
      return true;
    case "offline":
      cloud.setOffline(msg.on);
      return true;
    default:
      throw new Error("unknown " + msg.type);
  }
}

port.on("message", async (msg) => {
  let reply;
  try {
    reply = { ok: true, value: await run(msg) };
  } catch (err) {
    reply = { ok: false, error: String(err && err.stack ? err.stack : err) };
  }
  port.postMessage(reply);
  Atomics.store(signal, 0, 1);
  Atomics.notify(signal, 0);
});
