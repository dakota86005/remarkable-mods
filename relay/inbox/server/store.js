// The relay's small memory, one JSON file written atomically:
// arrivals (for the tablet), refused (why), progress (retries), seen (done).
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

const KEEP = { arrivals: 200, refused: 50, seen: 2000 };

export class Store {
  constructor(path) {
    this.path = path;
    this.data = { arrivals: [], refused: [], progress: {}, seen: [] };
    try {
      const saved = JSON.parse(readFileSync(path, "utf8"));
      // Take only the parts that have the right shape, so a damaged file
      // can't stop the service from starting.
      for (const k of ["arrivals", "refused", "seen"]) if (Array.isArray(saved[k])) this.data[k] = saved[k];
      if (saved.progress && typeof saved.progress === "object" && !Array.isArray(saved.progress)) this.data.progress = saved.progress;
    } catch {
      /* first run */
    }
  }
  save() {
    mkdirSync(dirname(this.path), { recursive: true, mode: 0o700 });
    const tmp = this.path + ".tmp";
    writeFileSync(tmp, JSON.stringify(this.data), { mode: 0o600 });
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
