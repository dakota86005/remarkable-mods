// "#study" in the subject: each PDF is rebuilt as a Study PDF (one reading
// column and a dotted note margin, sized for the Paper Pro) before it is
// filed. Same code as the free web tool in docs/study/.
//
// The PDF libraries are loaded only when a #study mail arrives, so the relay
// keeps working if they are missing. A PDF that can't be rebuilt is filed as
// it came, with a note in the log; the mail is never refused for it.

const TAG = /(^|\s)#study\b/i;

export function wantsStudy(subject) {
  return TAG.test(String(subject || ""));
}

export function withoutTag(subject) {
  return String(subject || "").replace(/(^|\s)#study\b/gi, " ").replace(/\s+/g, " ").trim();
}

let deps = null;
async function load() {
  if (!deps) {
    const [pdfjs, PDFLib, canvas, core] = await Promise.all([
      import("pdfjs-dist/legacy/build/pdf.mjs"),
      import("pdf-lib"),
      import("@napi-rs/canvas"),
      import("../../../docs/study/study-core.js"),
    ]);
    deps = { pdfjs, PDFLib, createCanvas: canvas.createCanvas, make: core.makeStudyPdf };
  }
  return deps;
}

/** files: [{filename, kind, bytes}] -> same list, PDFs rebuilt where possible. */
export async function studyFiles(files, { log = () => {}, options = {} } = {}) {
  const out = [];
  for (const f of files) {
    if (f.kind !== "pdf") { out.push(f); continue; }
    try {
      const d = await load();
      const r = await d.make(new Uint8Array(f.bytes), { device: "paper-pro", ...options }, d);
      out.push({ ...f, bytes: r.bytes, filename: f.filename.replace(/\.pdf$/i, "") + " (study).pdf" });
      log(`study: ${f.filename} ${r.sourcePages} -> ${r.pages} pages`);
    } catch (err) {
      log(`study: ${f.filename} filed as sent: ${String((err && err.message) || err).slice(0, 160)}`);
      out.push(f);
    }
  }
  return out;
}
