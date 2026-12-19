// Study PDFs: the shared converter (docs/study/study-core.js) on a made-up
// two-column paper, and the relay's "#study" subject tag.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PDFDocument, StandardFonts } from "pdf-lib";
import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import { studyFiles, wantsStudy, withoutTag } from "../server/study.js";

const WORDS = "the quick brown fox jumps over lazy dogs while scholars annotate margins with careful notes about methods".split(" ");

async function twoColumnPaper(pages = 2) {
  const doc = await PDFDocument.create();
  const font = await doc.embedFont(StandardFonts.TimesRoman);
  let w = 0;
  for (let p = 0; p < pages; p++) {
    const page = doc.addPage([612, 792]);
    page.drawText("A Paper Title That Spans Both Columns", { x: 120, y: 730, size: 18, font });
    for (const x0 of [54, 318]) {
      for (let line = 0; line < 52; line++) {
        let s = "";
        while (font.widthOfTextAtSize(s + " " + WORDS[w % WORDS.length], 10) < 238) s += (s ? " " : "") + WORDS[w++ % WORDS.length];
        page.drawText(s, { x: x0, y: 690 - line * 12, size: 10, font });
      }
    }
    page.drawText(String(p + 1), { x: 300, y: 30, size: 9, font });
  }
  return doc.save();
}

test("#study tag is found and taken out of the title", () => {
  assert.ok(wantsStudy("Cardiology: Heart failure review #study"));
  assert.ok(wantsStudy("#Study"));
  assert.ok(!wantsStudy("Case study notes"));
  assert.ok(!wantsStudy("bad#study"));
  assert.equal(withoutTag("Cardiology: Heart failure review #study"), "Cardiology: Heart failure review");
});

test("a two-column paper becomes one column on 3:4 pages with a margin", async () => {
  const src = await twoColumnPaper(2);
  const log = [];
  const [f] = await studyFiles([{ filename: "paper.pdf", kind: "pdf", bytes: src }], { log: (s) => log.push(s) });
  assert.equal(f.filename, "paper (study).pdf");
  assert.match(log[0], /paper\.pdf 2 -> \d+ pages/);
  const out = await pdfjs.getDocument({ data: new Uint8Array(f.bytes) }).promise;
  assert.ok(out.numPages >= 4, "each column is its own stretch of page, so there are more pages");
  const p1 = await out.getPage(1);
  const [, , w, h] = p1.view;
  assert.equal(Math.round(w), 540);
  assert.equal(Math.round(h), 720);
  // reading order: the whole left column comes before the right column
  const text = (await p1.getTextContent()).items.filter((i) => i.str.trim());
  const xs = text.filter((i) => i.str.length > 30).map((i) => i.transform[4]);
  assert.ok(xs.length > 10);
  assert.ok(Math.max(...xs) - Math.min(...xs) < 400, "only one column of source text per output column");
});

test("a PDF that can't be read is filed as it came", async () => {
  const bad = new TextEncoder().encode("%PDF-1.4\nnot really a pdf\n");
  const log = [];
  const [f] = await studyFiles([{ filename: "x.pdf", kind: "pdf", bytes: bad }, { filename: "b.epub", kind: "epub", bytes: new Uint8Array(4) }].slice(0, 1), { log: (s) => log.push(s) });
  assert.equal(f.filename, "x.pdf");
  assert.equal(f.bytes, bad);
  assert.match(log[0], /filed as sent/);
});
