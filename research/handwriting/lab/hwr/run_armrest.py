"""Run armrest's english_ascii.tflite on HWR Lab pages, replicating armrest src/ink.rs + src/math.rs + src/ml.rs.
usage: run_armrest.py <db> <doc dir with <entryId>/<page>.rm> <model> [k_mult]
"""
import sys, os, math, time, json, resource, statistics, re
import numpy as np
from rmscene import read_tree, scene_items as si
@classmethod
def _m(cls, v):
    o = int.__new__(cls, v); o._value_ = v; o._name_ = f'U{v}'; return o
si.PenColor._missing_ = _m
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))  # ocotillo_index.py
import ocotillo_index as oi
CHARS = " 0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
ID = 'f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f'
MED = set()  # filled from MED_FILE: domain words always kept, even in holdout
if os.environ.get('MED_FILE'): MED = {w.strip().lower() for w in open(os.environ['MED_FILE']) if w.strip()}
DB, DOCS, MODEL = sys.argv[1:4]; KM = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
MODE = sys.argv[5] if len(sys.argv) > 5 else 'line'   # 'line' or 'word'
ENTRY = os.environ.get('ENTRY', ID)          # entryId, or 'ALL' for every indexed page
LMFILE = os.environ.get('LM') == '1'          # use the vocabulary language model
LM_HOLDOUT = os.environ.get('LM_HOLDOUT') == '1'   # drop the current document's own words from the LM (honest test)
QUIET = os.environ.get('QUIET') == '1'        # aggregate numbers only, no text in the output

def load_points(rm):
    out = {}
    def walk(g):
        for it in g.children.sequence_items():
            v = it.value
            if isinstance(v, si.Group): walk(v)
            elif isinstance(v, si.Line): out[(it.item_id.part1, it.item_id.part2)] = v.points
    walk(read_tree(open(rm, 'rb')).root); return out

# ---- time reconstruction (the .rm format stores no timestamps)
def calib_k(allpts):
    # choose k so the median pen speed is ~360 px/s (~40 mm/s at ~229 dpi): v = speed * k
    sp = [b.speed for pts in allpts for b in pts[1:] if b.speed > 0]
    return 360.0 / statistics.median(sp)
def build_ink(strokes, k):
    """strokes: list of rmscene point lists, in writing order. returns list of strokes of (x, y, t)."""
    ink, t = [], 0.0; last = None
    for pts in strokes:
        if last is not None:
            t += 0.1 + math.dist(last, (pts[0].x, pts[0].y)) / 600.0
        st = [(pts[0].x, pts[0].y, t)]
        for a, b in zip(pts, pts[1:]):
            d = math.dist((a.x, a.y), (b.x, b.y)); v = max(b.speed, 1) * k
            t += d / v; st.append((b.x, b.y, t))
        ink.append(st); last = (pts[-1].x, pts[-1].y)
    return ink

# ---- armrest preprocessing, ported line by line
def normalize(ink, target_height=1.0):
    xs = [p[0] for s in ink for p in s]; ys = [p[1] for s in ink for p in s]; ts = [p[2] for s in ink for p in s]
    h = max(ys) - min(ys); scale = target_height / h if h > 0 else 1.0   # rust divides by zero -> inf; guard
    return [[((x - min(xs)) * scale, (y - min(ys)) * scale, t - min(ts)) for x, y, t in s] for s in ink]
def smooth(ink, half_life=0.01, span=3):
    out = []
    for s in ink:
        s2 = list(s)  # rust smooths in place, so later points see already-smoothed earlier x/y
        for i in range(len(s2)):
            r = min(i, span, len(s2) - 1 - i); cz = s2[i][2]; x = y = w = 0.0
            for p in s2[i - r:i + r + 1]:
                wt = 0.5 ** (abs(p[2] - cz) / half_life); x += p[0] * wt; y += p[1] * wt; w += wt
            s2[i] = (x / w, y / w, s2[i][2])
        out.append(s2)
    return out
def min_distance(ink, d):
    d2 = d * d; out = []
    for s in ink:
        if not s: out.append([]); continue
        r = [s[0]]; lk = s[0]
        for n in s[1:]:
            if (n[0] - lk[0]) ** 2 + (n[1] - lk[1]) ** 2 >= d2: r.append(n); lk = n
        if s[-1] != lk: r.append(s[-1])
        out.append(r)
    return out
def seg_d2(p0, p1, q):
    if p0 == p1: return (p0[0] - q[0]) ** 2 + (p0[1] - q[1]) ** 2
    ux, uy = p1[0] - p0[0], p1[1] - p0[1]; vx, vy = q[0] - p0[0], q[1] - p0[1]
    t = (ux * vx + uy * vy) / (ux * ux + uy * uy)
    if t <= 0: return vx * vx + vy * vy
    if t >= 1: return (p1[0] - q[0]) ** 2 + (p1[1] - q[1]) ** 2
    px, py = p0[0] + ux * t, p0[1] + uy * t; return (px - q[0]) ** 2 + (py - q[1]) ** 2
def douglas_peucker(ink, d):
    d2 = d * d; out = []
    for s in ink:
        r = []; stack = [(0, len(s) - 1)]
        while stack:
            a, b = stack.pop()
            best = max(((i, seg_d2(s[a][:2], s[b][:2], s[i][:2])) for i in range(a + 1, b)), key=lambda z: z[1], default=None)
            if best and best[1] > d2: stack.append((best[0], b)); stack.append((a, best[0]))
            else: r.append(s[a])
        r.append(s[-1]); out.append(r)
    return out
def encode(ink, maxlen=512):
    n = normalize(ink); n = smooth(n); n = min_distance(n, 0.05); n = douglas_peucker(n, 0.01)
    flat = [(p, i == len(s) - 1) for s in n for i, p in enumerate(s)]
    buf = np.zeros((1, maxlen, 4), np.float32); last = flat[0][0]
    for i, (p, up) in enumerate(flat[:maxlen]):
        buf[0, i] = (p[0] - last[0], p[1] - last[1], p[2] - last[2], 1.0 if up else 0.0); last = p
    return buf, min(len(flat), maxlen), len(flat)

def greedy(out):
    res, last = [], len(CHARS)
    for row in out:
        m = int(np.argmax(row))
        if m < len(CHARS) and m != last: res.append(CHARS[m])
        last = m
    return ''.join(res)
class Dict:
    """armrest src/bin/test-tflite.rs `Dict` LanguageModel, adapted: armrest's version is for Zork commands
    (lowercase only, words truncated to 6 chars). Here: any model character is allowed, words are matched
    case-insensitively and in full; separators are space . , (as in armrest)."""
    VALID, INVALID = 1.0, 0.001
    SEP = " .,"
    def __init__(self, words):
        import bisect; self.bisect = bisect
        self.words = sorted({w.lower() for w in words if w})
        self.set = set(self.words)
    def contains_prefix(self, prefix):
        i = self.bisect.bisect_left(self.words, prefix)
        return i < len(self.words) and self.words[i].startswith(prefix)
    def odds(self, inp, ch):
        ws = max(inp.rfind(c) for c in self.SEP) + 1
        prefix = inp[ws:].lower()
        if ch in self.SEP:
            return self.VALID if (prefix in self.set or not prefix) else self.INVALID
        if self.contains_prefix(prefix):
            return self.VALID if self.contains_prefix(prefix + ch.lower()) else self.INVALID
        return self.VALID
    def odds_end(self, prefix):
        return self.odds(prefix, ' ')

def beam(out, width=64, lm=None):
    """armrest src/ml.rs beam_decode, including where it applies the LM (new chars and real repeats, not merges)."""
    blank = len(CHARS); beams = {(): [1.0, 0.0]}   # prefix -> [p_blank, p_nonblank]
    for row in out:
        cand = {}
        for c, pc in enumerate(row):
            pc = float(pc)
            for pre, (pb, pnb) in beams.items():
                if c == blank:
                    e = cand.setdefault(pre, [0.0, 0.0]); e[0] += (pb + pnb) * pc
                else:
                    lo = lm.odds(''.join(CHARS[x] for x in pre), CHARS[c]) if lm else 1.0
                    if pre and pre[-1] == c:
                        e = cand.setdefault(pre, [0.0, 0.0]); e[1] += pnb * pc
                        e = cand.setdefault(pre + (c,), [0.0, 0.0]); e[1] += pb * pc * lo
                    else:
                        e = cand.setdefault(pre + (c,), [0.0, 0.0]); e[1] += (pb + pnb) * pc * lo
        beams = dict(sorted(cand.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:width])
    def final(kv):
        s_ = ''.join(CHARS[c] for c in kv[0]); return (kv[1][0] + kv[1][1]) * (lm.odds_end(s_) if lm else 1.0)
    best = max(beams.items(), key=final)[0]
    return ''.join(CHARS[c] for c in best)

_DOCWORDS = {}
def make_lm(eid):
    """Vocabulary = domain list (MED_FILE) + every word the cloud index holds; with LM_HOLDOUT=1 the
    document under test contributes none of its own words (otherwise the LM has seen the answers)."""
    if not _DOCWORDS:
        for e, t in con.execute("select entryId, handwrittenText from search where type=1"):
            _DOCWORDS.setdefault(e, set()).update(w for w in (t or '').split())
    words = set(MED)
    for k, v in _DOCWORDS.items():
        if not (LM_HOLDOUT and k == eid): words |= v
    return Dict(words)

def lev(a, b):
    p = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        c = [i]
        for j, cb in enumerate(b, 1): c.append(min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (ca != cb)))
        p = c
    return p[-1]

try:
    from ai_edge_litert.interpreter import Interpreter
except ImportError:
    from tflite_runtime.interpreter import Interpreter
it = Interpreter(MODEL); inp = it.get_input_details()[0]; outd = it.get_output_details()[0]
it.resize_tensor_input(inp['index'], [1, 512, 4]); it.allocate_tensors()
con = oi.open_native(os.path.abspath(DB))
q = "select entryId, pageId, handwrittenText, wordStrokes from search where type=1" + ("" if ENTRY == 'ALL' else " and entryId=?")
rows = con.execute(q, () if ENTRY == 'ALL' else (ENTRY,)).fetchall()
import glob
def rm_path(e, pid):
    for d in DOCS.split(':'):   # several roots allowed, first match wins
        c = glob.glob(os.path.join(d, '**', e, pid + '.rm'), recursive=True)
        if c: return c[0]
    return None
report = {"k_mult": KM, "mode": MODE, "pages": []}
for eid, pid, text, ws in rows:
    rp = rm_path(eid, pid)
    if not rp: continue
    pts = load_points(rp)
    lm = make_lm(eid) if LMFILE else None
    k = calib_k(pts.values()) * KM
    words = text.split(); ids = oi.parse_word_strokes(ws or '')
    lines = text.split('\n'); page = {"page": pid[:8], "doc": eid[:8], "lines": []}; wi = 0; E = N = Eb = 0
    units = []
    for ln in lines:
        nw = len(ln.split())
        if MODE == 'word': units += [(w, ids[wi + j]) for j, w in enumerate(ln.split())]
        else: units.append((ln, [s for w in ids[wi:wi + nw] for s in w]))
        wi += nw
    EA = NA = 0
    for ln, sids in units:
        sids = [s for s in sids if s in pts]
        if not sids: continue
        order = sorted(set(sids), key=lambda s: s[1])           # CRDT counter = writing order
        ink = build_ink([pts[s] for s in order], k)
        buf, n, total = encode(ink)
        t0 = time.perf_counter(); it.reset_all_variables(); it.set_tensor(inp['index'], buf); it.invoke()
        out = it.get_tensor(outd['index'])[0][:n]; t1 = time.perf_counter()
        g = greedy(out); b = beam(out, lm=lm); t2 = time.perf_counter()
        ref = ' '.join(ln.split())
        eg, eb = lev(ref, g), lev(ref, b); E += eg; Eb += eb; N += len(ref)
        ra = ''.join(ch for ch in ref if ch in CHARS).strip()   # reference restricted to the model's alphabet
        EA += lev(ra.replace(' ', ''), b.replace(' ', '')); NA += len(ra.replace(' ', ''))
        page["lines"].append({"cloud": ref, "greedy": g, "beam": b, "steps": total, "truncated": total > 512,
                              "ms_invoke": round((t1 - t0) * 1000, 1), "ms_beam": round((t2 - t1) * 1000, 1),
                              "cer_greedy": round(eg / max(1, len(ref)), 2), "cer_beam": round(eb / max(1, len(ref)), 2)})
    page["_E"], page["_N"] = Eb, N
    page["cer_greedy"] = round(E / max(1, N), 3); page["cer_beam"] = round(Eb / max(1, N), 3)
    page["cer_beam_ascii_nospace"] = round(EA / max(1, NA), 3)
    if MODE == "word": page["word_exact"] = sum(1 for l in page["lines"] if l["beam"].strip() == l["cloud"]); page["n_words"] = len(page["lines"])
    report["pages"].append(page)
report["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 1)  # macOS: bytes
report["model_input"] = str(inp['shape']); report["model_output"] = str(outd['shape'])
if QUIET:
    for p in report["pages"]: p.pop("lines", None)
tot = lambda key: sum(p[key] for p in report["pages"] if key in p)
if MODE == "word":
    report["total_words"] = tot("n_words"); report["total_exact"] = tot("word_exact")
report["total_cer_beam"] = round(sum(p["_E"] for p in report["pages"]) / max(1, sum(p["_N"] for p in report["pages"])), 3)
for p in report["pages"]: p.pop("_E", None); p.pop("_N", None)
print(json.dumps(report, indent=1, ensure_ascii=False))
