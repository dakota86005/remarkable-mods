// Render a sample December 2026 book to a PDF (no network, no cloud):
//   TZ=America/Phoenix node daybook/preview.mjs out.pdf --typst <bin> --fonts <dir>
import { writeFileSync } from "node:fs";
import { buildMonth, typeset } from "./book.js";
import { colorFor } from "./calendars.js";

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const out = process.argv[2] || "daybook-preview.pdf";
const at = (d, h, mm = 0) => new Date(2026, 11, d, h, mm).getTime();
const day = (d) => new Date(2026, 11, d).getTime();
const work = { name: "Work" }, home = { name: "Home", personal: true };
const ev = (cal, t, s, e, a = 0) => ({ t, s, e, a, cal: cal.name, color: colorFor(t, cal) });
export const SAMPLE = [
  ev(work, "Interview season", day(1), day(6), 1),
  ev(work, "FM Interview Day · Block 1", at(2, 8, 15), at(2, 10)),
  ev(work, "FM Interview Day · Block 2", at(2, 10, 15), at(2, 12)),
  ev(work, "Sports Medicine Knee Lecture - Dr. Lancaster", at(2, 12, 30), at(2, 13, 30)),
  ev(work, "Precepting - Backup", at(2, 13, 30), at(2, 17)),
  ev(work, "Resident/Fellow Well-Being", at(2, 14, 30), at(2, 15)),
  ev(home, "Dentist", at(3, 9), at(3, 10)),
  ev(work, "Clinic", at(7, 8), at(7, 12)), ev(work, "Didactics", at(7, 13), at(7, 17)),
  ev(work, "Clinic", at(8, 8), at(8, 17)), ev(home, "Haircut", at(8, 17, 30), at(8, 18, 15)),
  ev(work, "Inpatient · Wards", day(9), day(16), 1),
  ev(work, "Noon conference", at(10, 12), at(10, 13)),
  ev(home, "Farmers market", at(12, 8), at(12, 10)),
  ev(work, "Journal club", at(18, 12), at(18, 13)),
  ev(work, "Night float", day(21), day(25), 1),
  ev(home, "Christmas", day(25), day(26), 1),
  ev(home, "Vacation", day(28), new Date(2027, 0, 2).getTime(), 1),
  ev(home, "NYE dinner", at(31, 19), at(31, 21)),
].sort((a, b) => a.s - b.s);

const place = { name: "Tempe", lat: 33.4255, lon: -111.94 };
const weather = { "2026-12-02": { sky: "Sunny", hi: 72, lo: 49 }, "2026-12-03": { sky: "Partly cloudy", hi: 70, lo: 48 } };
const { ops } = buildMonth(2026, 12, { events: SAMPLE, place, weather, today: new Date(2026, 11, 2) });
const pdf = await typeset(ops, { typst: arg("--typst", "typst"), fonts: arg("--fonts", "/usr/local/share/daybook/fonts") });
writeFileSync(out, pdf);
console.log(`${out}: ${ops.length} pages, ${pdf.length} bytes`);
