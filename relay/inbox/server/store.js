// The relay's small memory, one JSON file written atomically:
// arrivals (for the tablet), refused (why), progress (retries), seen (done),
// unlabelled (done, but Gmail hasn't taken the label yet).
import { closeSync, fsyncSync, mkdirSync, openSync, readFileSync, renameSync, writeSync } from "node:fs";
import { dirname } from "node:path";

const KEEP = { arrivals: 200, refused: 50, seen: 2000 };
const LISTS = ["arrivals", "refused", "seen"];
const MAPS = ["progress", "unlabelled"];

export class Store {
  constructor(path, { log = (...a) => console.error(...a) } = {}) {
    this.path = path;
    this.data = { arrivals: [], refused: [], progress: {}, seen: [], unlabelled: {} };
    let text = null;
    try {
      text = readFileSync(path, "utf8");
    } catch (err) {
      if (err.code !== "ENOENT") throw err; // unreadable is not the same as new
    }
    if (text === null) return; // first run
    try {
      const saved = JSON.parse(text);
      for (const k of LISTS) if (Array.isArray(saved[k])) this.data[k] = saved[k];
      for (const k of MAPS) if (saved[k] && typeof saved[k] === "object" && !Array.isArray(saved[k])) this.data[k] = saved[k];
    } catch (err) {
      // Keep the damaged file for a look rather than writing over it.
      const aside = `${path}.corrupt-${Date.now()}`;
      try {
        renameSync(path, aside);
      } catch {
        /* nothing to keep */
      }
      log(`state file was unreadable (${err.message}); starting fresh, old copy at ${aside}`);
    }
  }
  save() {
    mkdirSync(dirname(this.path), { recursive: true, mode: 0o700 });
    const tmp = this.path + ".tmp";
    const fd = openSync(tmp, "w", 0o600);
    try {
      writeSync(fd, JSON.stringify(this.data));
      fsyncSync(fd); // so a power cut can't leave an empty file behind the rename
    } finally {
      closeSync(fd);
    }
    renameSync(tmp, this.path);
  }
  prepend(key, entries) {
    if (!entries.length) return;
    this.data[key] = entries.concat(this.data[key]).slice(0, KEEP[key]);
  }
  hasSeen(id) {
    return this.data.seen.includes(id);
  }
  markSeen(id) {
    if (!this.hasSeen(id)) this.data.seen = this.data.seen.concat([id]).slice(-KEEP.seen);
  }
}
