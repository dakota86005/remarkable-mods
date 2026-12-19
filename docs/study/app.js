import * as pdfjs from "./vendor/pdf.min.mjs";
import * as PDFLib from "./vendor/pdf-lib.esm.min.js";
import { makeStudyPdf, DEFAULTS, DEVICES } from "./study-core.js";

const base = new URL("./vendor/", import.meta.url).href;
pdfjs.GlobalWorkerOptions.workerSrc = base + "pdf.worker.min.mjs";
const docParams = {
  cMapUrl: base + "pdfjs/cmaps/",
  cMapPacked: true,
  standardFontDataUrl: base + "pdfjs/standard_fonts/",
  wasmUrl: base + "pdfjs/wasm/",
  iccUrl: base + "pdfjs/iccs/",
};
const deps = {
  pdfjs, PDFLib, docParams,
  createCanvas: (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h }),
};

const $ = (s) => document.querySelector(s);
const form = $("#settings");
const list = $("#files");
const jobs = [];
let shown = null;     // job in the preview
let previewPage = 0;  // first page of the pair shown

// ---------- settings ----------
const KEY = "wide-margin-settings";
function readSettings() {
  const f = new FormData(form);
  return {
    device: f.get("device"),
    margin: f.get("margin"),
    side: f.get("side"),
    width: Number(f.get("width")),
    labels: f.get("labels") === "on",
    headers: f.get("headers") === "on",
  };
}
function writeSettings(s) {
  form.device.value = s.device;
  for (const r of form.querySelectorAll('[name="margin"]')) r.checked = r.value === s.margin;
  for (const r of form.querySelectorAll('[name="side"]')) r.checked = r.value === s.side;
  form.width.value = s.width;
  form.labels.checked = s.labels;
  form.headers.checked = s.headers;
}
try {
  const saved = JSON.parse(localStorage.getItem(KEY) || "null");
  if (saved) writeSettings({ ...DEFAULTS, ...saved });
} catch { /* first visit */ }
function syncWidth() { $("#widthOut").textContent = Math.round(form.width.value * 100) + "%"; }
syncWidth();

let rerun = null;
form.addEventListener("input", (e) => {
  syncWidth();
  localStorage.setItem(KEY, JSON.stringify(readSettings()));
  // live: rebuild finished files with the new settings (debounced for the slider)
  clearTimeout(rerun);
  rerun = setTimeout(() => { for (const j of jobs) if (j.state !== "working") queue(j); }, e.target.type === "range" ? 350 : 0);
});

// ---------- files ----------
const drop = $("#drop");
$("#file").addEventListener("change", (e) => { addFiles(e.target.files); e.target.value = ""; });
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#file").click(); } });
for (const ev of ["dragenter", "dragover"]) document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); });
for (const ev of ["dragleave", "drop"]) document.addEventListener(ev, (e) => { e.preventDefault(); if (ev === "drop" || e.target === drop) drop.classList.remove("over"); });
document.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

async function addFiles(files) {
  for (const f of [...files]) {
    if (!/\.pdf$/i.test(f.name) && f.type !== "application/pdf") continue;
    const job = { name: f.name, bytes: new Uint8Array(await f.arrayBuffer()), state: "waiting", out: null, el: null, url: null };
    jobs.push(job);
    renderJob(job);
    queue(job);
  }
}

let chain = Promise.resolve();
function queue(job) {
  job.state = "waiting";
  job.pending = true;
  renderJob(job);
  chain = chain.then(() => run(job));
}

async function run(job) {
  if (!job.pending) return;
  job.pending = false;
  job.state = "working";
  job.progress = 0;
  renderJob(job);
  const settings = readSettings();
  try {
    const res = await makeStudyPdf(job.bytes, settings, deps, (d, n, phase) => {
      job.progress = phase === "read" ? (d / n) * 0.7 : 0.7 + (d / n) * 0.3;
      setBar(job);
    });
    if (job.pending) return; // settings changed meanwhile; the newer run follows
    job.out = res;
    job.settings = settings;
    if (job.url) URL.revokeObjectURL(job.url);
    job.url = URL.createObjectURL(new Blob([res.bytes], { type: "application/pdf" }));
    job.state = "done";
    renderJob(job);
    if (!shown || shown === job) showPreview(job, shown === job ? previewPage : 0);
  } catch (err) {
    console.error(err);
    job.state = "error";
    job.error = /password/i.test(String(err && err.message)) ? "This PDF is password protected." : "Couldn't read this PDF. " + String((err && err.message) || err).slice(0, 120);
    renderJob(job);
  }
}

const outName = (name) => name.replace(/\.pdf$/i, "") + " (study).pdf";

function setBar(job) {
  const bar = job.el && job.el.querySelector(".bar i");
  if (bar) bar.style.width = Math.round(job.progress * 100) + "%";
}

function renderJob(job) {
  if (!job.el) {
    job.el = document.createElement("li");
    list.appendChild(job.el);
  }
  const el = job.el;
  el.className = "job " + job.state + (shown === job ? " shown" : "");
  const r = job.out;
  let meta = "";
  if (job.state === "working" || job.state === "waiting") meta = `<span class="bar"><i style="width:${Math.round((job.progress || 0) * 100)}%"></i></span>`;
  else if (job.state === "error") meta = `<span class="err">${esc(job.error)}</span>`;
  else if (r) {
    const notes = [];
    if (r.twoColumn === 0 && !r.scanned) notes.push("no columns found, kept as one");
    if (r.scanned) notes.push(`${r.scanned} scanned page${r.scanned > 1 ? "s" : ""} read from the image`);
    meta = `<span class="meta">${r.sourcePages} page${r.sourcePages > 1 ? "s" : ""} → ${r.pages} study pages${notes.length ? " · " + notes.join(" · ") : ""}</span>`;
  }
  el.innerHTML = `
    <button class="name" type="button" ${job.state === "done" ? "" : "disabled"}>${esc(job.name)}</button>
    ${meta}
    <span class="acts">
      ${job.state === "done" ? `<a class="dl" href="${job.url}" download="${esc(outName(job.name))}">Download</a>` : ""}
      <button class="x" type="button" aria-label="Remove">×</button>
    </span>`;
  el.querySelector(".name").onclick = () => showPreview(job, 0);
  el.querySelector(".x").onclick = () => removeJob(job);
}

function removeJob(job) {
  job.pending = false;
  const i = jobs.indexOf(job);
  if (i >= 0) jobs.splice(i, 1);
  job.el.remove();
  if (job.url) URL.revokeObjectURL(job.url);
  if (shown === job) {
    shown = null;
    const next = jobs.find((j) => j.state === "done");
    if (next) showPreview(next, 0); else clearPreview();
  }
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// ---------- preview ----------
let previewDoc = null;
let previewToken = 0;
async function showPreview(job, first) {
  const token = ++previewToken;
  const prevShown = shown;
  shown = job;
  if (prevShown && prevShown !== job) renderJob(prevShown);
  renderJob(job);
  if (previewDoc && previewDoc.job !== job.out) { previewDoc.task.destroy(); previewDoc = null; }
  if (!previewDoc) {
    const task = pdfjs.getDocument({ data: job.out.bytes.slice(), ...docParams });
    previewDoc = { task, doc: await task.promise, job: job.out };
  }
  if (token !== previewToken) return;
  const doc = previewDoc.doc;
  const n = doc.numPages;
  previewPage = Math.max(0, Math.min(first, n - 1));
  const box = $("#preview");
  box.classList.remove("empty");
  const frag = document.createDocumentFragment();
  const want = Math.min(2, n - previewPage);
  for (let k = 0; k < want; k++) {
    const page = await doc.getPage(previewPage + 1 + k);
    const cssW = Math.min(360, (box.clientWidth - 24) / want);
    const vp1 = page.getViewport({ scale: 1 });
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const vp = page.getViewport({ scale: (cssW / vp1.width) * dpr });
    const c = document.createElement("canvas");
    c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
    c.style.width = cssW + "px";
    c.className = "pg";
    await page.render({ canvasContext: c.getContext("2d"), viewport: vp, canvas: c }).promise;
    if (token !== previewToken) return;
    frag.appendChild(c);
  }
  box.replaceChildren(frag);
  $("#pager").hidden = n <= 2;
  $("#pageInfo").textContent = `${previewPage + 1}${want > 1 ? "–" + (previewPage + want) : ""} of ${n}`;
  $("#prev").disabled = previewPage === 0;
  $("#next").disabled = previewPage + want >= n;
  const dev = DEVICES[job.settings.device];
  $("#sizeHint").textContent = `Pages sized for the ${dev.name} screen.`;
}
function clearPreview() {
  if (previewDoc) { previewDoc.task.destroy(); previewDoc = null; }
  const box = $("#preview");
  box.classList.add("empty");
  box.innerHTML = '<div class="placeholder"><div class="sheet"><div class="col"></div><div class="mar"></div></div><p>Your first pages show here.</p></div>';
  $("#pager").hidden = true;
}
$("#prev").onclick = () => shown && showPreview(shown, previewPage - 2);
$("#next").onclick = () => shown && showPreview(shown, previewPage + 2);
document.addEventListener("keydown", (e) => {
  if (!shown || e.target.closest("input,select")) return;
  if (e.key === "ArrowRight") $("#next").click();
  if (e.key === "ArrowLeft") $("#prev").click();
});
