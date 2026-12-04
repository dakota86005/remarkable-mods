// Printed text of PDFs (and ebooks, through the PDF reMarkable makes of them)
// plus the passages you highlighted. Each PDF is downloaded to a temp folder,
// read with pdftotext and deleted: only text is kept.
import { execFile } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { promisify } from "node:util";

const run = promisify(execFile);
const MAX_PDF = 80 * 1024 * 1024;
const HERE = new URL(".", import.meta.url).pathname;

export function splitPages(text) {
  const pages = String(text).split("\f");
  if (pages.length && !pages[pages.length - 1].trim()) pages.pop();
  return pages.map((p) => p.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim());
}

const rmHashOf = (entries) =>
  createHash("sha256")
    .update(entries.map((e) => `${e.id}:${e.hash}`).sort().join("\n"))
    .digest("hex");

export function makeDocReader({ api, store, log = () => {}, python = "python3", pythonPath = "" }) {
  async function pdfText(bytes) {
    const dir = mkdtempSync(join(tmpdir(), "paper-notes-pdf-"));
    try {
      const file = join(dir, "doc.pdf");
      writeFileSync(file, bytes, { mode: 0o600 });
      const { stdout } = await run("pdftotext", ["-enc", "UTF-8", "-q", file, "-"], { maxBuffer: 64 * 1024 * 1024, timeout: 120000 });
      return splitPages(stdout);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  }

  async function highlights(rmEntries) {
    if (!rmEntries.length) return {};
    const dir = mkdtempSync(join(tmpdir(), "paper-notes-rm-"));
    try {
      const args = [join(HERE, "highlights.py")];
      for (const e of rmEntries) {
        const pageId = e.id.split("/").pop().replace(/\.rm$/, "");
        const file = join(dir, `${pageId}.rm`);
        writeFileSync(file, await api.raw.getHash(e), { mode: 0o600 });
        args.push(`${pageId}=${file}`);
      }
      const env = { ...process.env, ...(pythonPath ? { PYTHONPATH: pythonPath } : {}) };
      const { stdout } = await run(python, args, { env, maxBuffer: 16 * 1024 * 1024, timeout: 120000 });
      const out = JSON.parse(stdout || "{}");
      if (out._error) {
        log(`highlights: ${out._error}`);
        return null;
      }
      return out;
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  }

  // Bring one PDF/ebook document up to date. `ref` is its cloud ItemRef.
  async function refresh(ref) {
    const { entries } = await api.raw.getEntries(ref);
    const pdf = entries.find((e) => e.id.endsWith(".pdf"));
    const rms = entries.filter((e) => e.id.endsWith(".rm"));
    const old = store.source(ref.id) || {};
    const update = {};
    if (pdf && pdf.hash !== old.pdf_hash) {
      if (pdf.size && pdf.size > MAX_PDF) {
        store.putDocText(ref.id, { pages: [], pdfHash: pdf.hash, note: "too large to read" });
        return "too large";
      }
      update.pages = await pdfText(await api.raw.getHash(pdf));
      update.pdfHash = pdf.hash;
    }
    const rmHash = rmHashOf(rms);
    if (rmHash !== old.rm_hash) {
      const h = await highlights(rms);
      if (h) {
        update.highlights = h;
        update.rmHash = rmHash;
      }
    }
    if (Object.keys(update).length) {
      store.putDocText(ref.id, update);
      return "updated";
    }
    return "same";
  }

  return { refresh };
}
