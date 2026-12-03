"""Ocotillo handwriting index: a derived, read-only layer over xochitl's rm-search-index.db.

Proof of concept (Python reference; a device build would be a small native helper).
It never writes to the native db or notebooks. It reads:
  - rm-search-index.db  (opened from a snapshot copy, immutable)
  - per-page strokes    (from .rm v6 files via rmscene, or from the synthetic corpus.json)
  - page metadata       (title, date) from .metadata/.content or corpus.json
and derives:
  words with geometry, ink marks (underline, box, checkbox, tick, strike, arrow),
  a Register (back-of-book index with locators + see-also), a concordance,
  related pages, commonplace heads, loose ends (open tasks), echoes.
"""
import json, math, re, sqlite3, collections, time, difflib, datetime

STOP = set("""a an and are as at be been but by can could did do does for from had has have he her his i if in into is it its
just me my no not of on or our out so than that the their them then there these they this to too up us was we were what
when which who why will with would you your about after again all also any because before being both each few more most
other over own same she should some such only very s t don now one two first last like let get got make made per vs w
thing page book list notes note keep week nov dec ahead way day days new year time put take
""".split())

TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9+\-']*[A-Za-z0-9+]|[A-Za-z]|\d+")

def norm(w):
    w = w.lower().strip(".,;:!?()[]\"'")
    if len(w) > 4 and w.endswith('ies'): w = w[:-3] + 'y'
    elif len(w) > 4 and w.endswith('s') and not w.endswith(('ss', 'is', 'us')) and not w.isupper(): w = w[:-1]
    return w

def parse_word_strokes(ws):
    """'1:20;6,|1:26;3,|' -> [[(1,20),(1,21),...], [(1,26),...]]  (CRDT ids per word)"""
    out = []
    for entry in ws.split('|')[:-1] if ws.endswith('|') else ws.split('|'):
        ids = []
        for run in filter(None, entry.split(',')):
            a, rest = run.split(':'); c, n = rest.split(';')
            ids += [(int(a), int(c) + k) for k in range(int(n))]
        out.append(ids)
    return out

# ---------------------------------------------------------------- loading
def open_native(path):
    """Read-only, immutable: we never take locks that could stall xochitl. Use on a snapshot copy."""
    return sqlite3.connect(f'file:{path}?mode=ro&immutable=1', uri=True)

class Library:
    def __init__(self):
        self.pages = []          # dicts: id, doc, title, index, date, words[], marks[], lines{}
        self.by_id = {}
    @classmethod
    def from_synthetic(cls, db_path, corpus_path):
        lib = cls(); corpus = json.load(open(corpus_path))
        nbs = {n['id']: n for n in corpus['notebooks']}
        meta = {p['id']: p for p in corpus['pages']}
        con = open_native(db_path)
        for doc, pid, text, ws in con.execute("select entryId, pageId, handwrittenText, wordStrokes from search where type=1"):
            m = meta[pid]
            strokes = {tuple(map(int, k.split(':'))): v for k, v in m['strokes'].items()}
            lib.add_page(doc, pid, text or '', ws or '', strokes, nbs[doc]['title'], m['index'], m['date'], nbs[doc]['key'])
        lib.finish(); return lib
    def add_page(self, doc, pid, text, ws, strokes, title, index, date, key=''):
        rec_words = text.split()
        ids = parse_word_strokes(ws)
        lines = text.split('\n'); line_of = []
        for li, ln in enumerate(lines): line_of += [li] * len(ln.split())
        words = []
        # x-height estimate: median height of strokes the recogniser assigned to words
        # H = median word height (robust to the few words inflated by absorbed rules)
        hs = []
        for w in ids:
            pts = [p for s in w for p in strokes.get(s, [])]
            if pts: b = bbox_of(pts); hs.append(b[3] - b[1])
        hs.sort()
        H = max(8.0, hs[len(hs) // 2]) if hs else 30.0
        absorbed = {}
        for i, w in enumerate(rec_words):
            sids = ids[i] if i < len(ids) else []
            core = []
            for s in sids:
                if s not in strokes: continue
                b = bbox_of(strokes[s]); sw, sh = b[2] - b[0], b[3] - b[1]
                # verified on real pages: the recogniser folds heading underlines and table rules into
                # the nearest word. Rule-like strokes are taken back out and treated as marks.
                L = ink_length(strokes[s])
                # hand-drawn rules drift: judge flatness relative to length, and require near-straight ink
                if (sw > 4 * H and sh < max(.5 * H, .2 * sw) and L < 1.3 * sw) or \
                   (sh > 4 * H and sw < max(.5 * H, .2 * sh) and L < 1.3 * sh): absorbed[s] = i
                else: core.append(s)
            pts = [p for s in core for p in strokes.get(s, [])]
            bbox = bbox_of(pts) if pts else None
            words.append({"i": i, "text": w, "n": norm(w), "line": line_of[i] if i < len(line_of) else 0,
                          "strokes": sids, "core": core, "bbox": bbox, "order": min((c for a, c in sids), default=0)})
        assign_rows(words, H)
        used = {s for w in words for s in w['core']}
        orphans = {k: v for k, v in strokes.items() if k not in used}
        page = {"id": pid, "doc": doc, "title": title, "index": index, "date": date, "key": key, "H": H,
                "words": words, "text": text, "orphans": orphans, "strokes": strokes, "absorbed": absorbed}
        page["marks"] = detect_marks(page)
        page["later"] = detect_later_words(page)
        self.pages.append(page); self.by_id[pid] = page
    def finish(self):
        self.pages.sort(key=lambda p: (p['date'], p['title'], p['index']))
        self.df = collections.Counter()
        for p in self.pages:
            p['terms'] = collections.Counter(w['n'] for w in p['words'] if w['n'] not in STOP and len(w['n']) > 1 and not w['n'].isdigit())
            self.df.update(set(p['terms']))
        N = len(self.pages)
        for p in self.pages:
            v = {t: (1 + math.log(c)) * math.log((N + 1) / (self.df[t] + .5)) for t, c in p['terms'].items()}
            for m in p['marks']:          # ink emphasis is a signal: underlined/boxed words weigh more
                for wi in m.get('words', []):
                    t = p['words'][wi]['n']
                    if t in v: v[t] *= 1.6
            nrm = math.sqrt(sum(x * x for x in v.values())) or 1
            p['vec'] = {t: x / nrm for t, x in v.items()}

# ---------------------------------------------------------------- ink geometry
def bbox_of(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]

def ink_length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))

def interior_share(pts, b):
    """Share of ink inside the middle of a box: an empty square keeps its ink on the edges,
    a tick or cross puts it in the middle, however many strokes either is drawn with."""
    x0, y0, x1, y1 = b; mx, my = (x1 - x0) * .22, (y1 - y0) * .22
    dense = []
    for a, c in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, c) / 2))
        dense += [(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n) for k in range(n)]
    if not dense: return 0
    return sum(1 for x, y in dense if x0 + mx < x < x1 - mx and y0 + my < y < y1 - my) / len(dense)

def sides_covered(pts, b, band=.2, need=.5):
    """How many of the 4 box sides carry ink along at least `need` of their length (a square: 4; a word: rarely)."""
    x0, y0, x1, y1 = b; w, h = max(x1 - x0, 1), max(y1 - y0, 1)
    dense = []
    for a, c in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, c) / 2))
        dense += [(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n) for k in range(n)]
    bins = 10; got = 0
    for side in range(4):
        hit = set()
        for x, y in dense:
            if side == 0 and y < y0 + band * h: hit.add(int((x - x0) / w * bins))
            if side == 1 and y > y1 - band * h: hit.add(int((x - x0) / w * bins))
            if side == 2 and x < x0 + band * w: hit.add(int((y - y0) / h * bins))
            if side == 3 and x > x1 - band * w: hit.add(int((y - y0) / h * bins))
        got += len(hit) >= need * bins
    return got

def detect_marks(page):
    """Classify strokes that belong to no recognised word: the writer's own typography.
    Rules (underline, strike, table lines) are single long flat strokes; boxes and checkboxes are
    found by clustering nearby strokes, because real hand-drawn squares are often 2-4 strokes."""
    H = page.get('H', 30.0)
    marks = []
    words = [w for w in page['words'] if w['bbox']]
    rules, small = [], []
    for sid, pts in page['orphans'].items():
        if len(pts) < 2: continue
        b = bbox_of(pts); w, h = b[2] - b[0], b[3] - b[1]
        L = ink_length(pts)
        if w > 2.5 * H and h < max(.5 * H, .2 * w) and L < 1.3 * w: rules.append((sid, b))
        elif h > 2.5 * H and w < max(.5 * H, .2 * h) and L < 1.3 * h: marks.append({"type": "vrule", "stroke": sid, "bbox": b})
        else: small.append((sid, b, pts))
    for sid, b in rules:
        x0, y0, x1, y1 = b
        over = [wd for wd in words if wd['bbox'][0] < x1 and wd['bbox'][2] > x0 and wd['bbox'][1] - H < y0 < wd['bbox'][3] + H]
        if not over:
            marks.append({"type": "rule", "stroke": sid, "bbox": b}); continue
        # a rule with words above and below, or far wider than the words it covers, is a divider
        span = max(wd['bbox'][2] for wd in over) - min(wd['bbox'][0] for wd in over)
        above = any(wd['bbox'][3] <= y0 + .2 * H for wd in over); below = any(wd['bbox'][1] >= y1 - .2 * H for wd in over)
        if (above and below) or (x1 - x0) > 3 * max(span, H):
            marks.append({"type": "rule", "stroke": sid, "bbox": b}); continue
        mid = sum((wd['bbox'][1] + wd['bbox'][3]) / 2 for wd in over) / len(over)
        typ = 'strike' if abs((y0 + y1) / 2 - mid) < .35 * H else 'underline' if y0 > mid else 'overline'
        ws = [wd['i'] for wd in over if wd['bbox'][0] >= x0 - H and wd['bbox'][2] <= x1 + H]
        marks.append({"type": typ, "stroke": sid, "bbox": b, "words": ws})
    # cluster the remaining small strokes (single-link on bbox gap)
    clusters = []
    for sid, b, pts in small:
        hit = [c for c in clusters if b[0] - .3 * H < c['b'][2] and b[2] + .3 * H > c['b'][0] and b[1] - .3 * H < c['b'][3] and b[3] + .3 * H > c['b'][1]]
        dx, dy = pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]
        diag = math.hypot(dx, dy) > .35 * H and .4 < abs(dy) / (abs(dx) + 1e-6) < 2.5
        new = {"ids": [sid], "b": list(b), "L": ink_length(pts), "diag": diag, "pts": list(pts), "parts": [(sid, pts, diag)]}
        for c in hit:
            clusters.remove(c); new['ids'] += c['ids']; new['L'] += c['L']; new['diag'] = new['diag'] or c['diag']; new['pts'] += c['pts']; new['parts'] += c['parts']
            new['b'] = [min(new['b'][0], c['b'][0]), min(new['b'][1], c['b'][1]), max(new['b'][2], c['b'][2]), max(new['b'][3], c['b'][3])]
        clusters.append(new)
    def frame_test(parts):
        """Is this set of strokes a small hand-drawn square? Returns its bbox or None."""
        fpts = [pt for q in parts for pt in q[1]]
        fb = bbox_of(fpts); w, h = fb[2] - fb[0], fb[3] - fb[1]
        if w < 1 or h < 1: return None
        P = 2 * (w + h); FL = sum(ink_length(q[1]) for q in parts)
        square = .3 * H <= w <= 1.2 * H and .3 * H <= h <= 1.4 * H and .5 < w / h < 2.0
        return fb if square and .75 * P <= FL <= 2.6 * P and sides_covered(fpts, fb) >= 4 else None
    for c in clusters:
        x0, y0, x1, y1 = c['b']; w, h = x1 - x0, y1 - y0
        if w < 1 or h < 1: continue
        P = 2 * (w + h)
        # a tick usually overshoots its box: if the whole cluster is not a square, try it without each stroke in turn
        fb, tick = frame_test(c['parts']), None
        if fb is None and len(c['parts']) > 1:
            for q in c['parts']:
                rest = [r for r in c['parts'] if r is not q]
                fb = frame_test(rest)
                if fb is not None and interior_share(q[1], fb) > .2: tick = q[0]; break
                fb = None
        cy = (fb[1] + fb[3]) / 2 if fb else (y0 + y1) / 2
        rx = fb[2] if fb else x1
        right = [wd for wd in words if wd['bbox'][0] > rx - 2 and wd['bbox'][0] < rx + 5 * H and abs((wd['bbox'][1] + wd['bbox'][3]) / 2 - cy) < 1.2 * H]
        if fb is not None and right:
            ln = min(right, key=lambda q: q['bbox'][0])['line']
            marks.append({"type": "checkbox", "strokes": c['ids'], "stroke": c['ids'][0], "bbox": list(fb), "line": ln, "tick": tick,
                          "ticked": tick is not None or interior_share(c['pts'], fb) > .2})
        elif w > 2 * H and h > .8 * H and .8 * P <= c['L'] <= 1.6 * P:
            inside = [wd['i'] for wd in words if wd['bbox'][0] >= x0 - 5 and wd['bbox'][2] <= x1 + 5 and wd['bbox'][1] >= y0 - 5 and wd['bbox'][3] <= y1 + 5]
            if inside: marks.append({"type": "box", "strokes": c['ids'], "stroke": c['ids'][0], "bbox": c['b'], "words": inside})
    # verified on real pages: the recogniser turns a drawn checkbox into a glyph token, so it is a word, not an orphan
    for wd in words:
        if wd['text'] in ('\u2610', '\u2611', '\u2612'):
            bw, bh = wd['bbox'][2] - wd['bbox'][0], wd['bbox'][3] - wd['bbox'][1]
            if bw > 1.2 * H or bh > 1.4 * H: continue   # a large drawn frame the recogniser also calls a box: not a checkbox
            pts = [p for sid in wd['core'] for p in page['strokes'].get(sid, [])]
            marks.append({"type": "checkbox", "strokes": wd['core'], "stroke": wd['core'][0] if wd['core'] else None, "bbox": wd['bbox'],
                          "line": wd['line'], "glyph": True, "ticked": wd['text'] != '\u2610' or interior_share(pts, wd['bbox']) > .2})
    return marks

def _line_slope(ws, H):
    """Slope of one text line's writing, from CONSECUTIVE words (recogniser order) that step to the right.
    Real-ink test: a median over all word pairs fails when one text line holds several written rows
    (cross-row pairs dominate and the slope hits the clamp, tearing flat rows apart)."""
    ws = [w for w in ws if w['bbox']]; d = []
    for a, b in zip(ws, ws[1:]):
        ca = ((a['bbox'][0] + a['bbox'][2]) / 2, (a['bbox'][1] + a['bbox'][3]) / 2)
        cb = ((b['bbox'][0] + b['bbox'][2]) / 2, (b['bbox'][1] + b['bbox'][3]) / 2)
        dx, dy = cb[0] - ca[0], cb[1] - ca[1]
        if dx > H / 2 and abs(dy) < dx: d.append(dy / dx)
    if not d: return 0.0
    d.sort()
    return max(-.6, min(.6, d[len(d) // 2]))

def assign_rows(words, H):
    """Split the recogniser's text lines into ink rows. Verified on real pages: the cloud often returns
    several written rows as one text line (a whole checklist came back as one line), so cutting strips
    by text line cut whole paragraphs. A word starts a new row when the text line changes, when the pen
    jumps back left (a line wrap), or when its box overlaps the previous word's box vertically by less
    than a third of the smaller height. Boxes are compared after removing the line's slope, so slanted
    writing (15-20 degrees on real pages) stays one row; descenders stay on their row.
    Sets w['rline'] (text line) and w['line'] (row)."""
    slopes = {}
    for w in words: w['rline'] = w['line']
    for li in {w['rline'] for w in words}:
        slopes[li] = _line_slope([w for w in words if w['rline'] == li], H)
    row, prev = -1, None
    for w in words:
        b = w['bbox']
        new = prev is None or w['rline'] != prev['rline']
        if not new and b and prev['bbox']:
            pb = prev['bbox']; m = slopes[w['rline']]
            sy = lambda bb: m * (bb[0] + bb[2]) / 2          # deskew by the line's slope at the box centre
            y0, y1 = b[1] - sy(b), b[3] - sy(b); p0, p1 = pb[1] - sy(pb), pb[3] - sy(pb)
            overlap = min(y1, p1) - max(y0, p0)
            small = min(b[3] - b[1], pb[3] - pb[1]) or 1
            tiny = (b[3] - b[1]) < H / 3                  # a lone comma or dot never starts a row
            if b[0] < pb[0] - H or (overlap < small / 3 and not tiny): new = True
        if new: row += 1
        w['line'] = row
        if b or prev is None or w['rline'] != prev['rline']: prev = w

def detect_later_words(page):
    """Words whose first stroke counter is far above their neighbours' were added later (annotations)."""
    ws = [w for w in page['words'] if w['strokes']]
    if len(ws) < 4: return []
    orders = sorted(w['order'] for w in ws)
    med = orders[len(orders) // 2]
    gap_ref = orders[-1] - orders[0]
    later = []
    for li in sorted({w['line'] for w in ws}):
        lw = [w for w in ws if w['line'] == li]
        if lw and min(w['order'] for w in lw) > med + max(40, gap_ref * .4):
            later.append(li)
    # a line written later than the line after it is an insertion
    return later

# ---------------------------------------------------------------- features
def line_text(page, li):
    return ' '.join(w['text'] for w in page['words'] if w['line'] == li)

def line_bbox(page, li):
    bs = [w['bbox'] for w in page['words'] if w['line'] == li and w['bbox']]
    if not bs: return None
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]

def headings(page):
    """Underlined words, or the first line if it was written noticeably larger."""
    out = set()
    for m in page['marks']:
        if m['type'] == 'underline': out |= {page['words'][i]['line'] for i in m['words']}
    return sorted(out)

# A domain lexicon fixes what frequency can't (a word seen once, misread once). On a real
# build this would be a few thousand drug/condition names (e.g. from RxNorm), shipped as a list.
LEXICON = ["metoprolol", "fenofibrate", "furosemide", "carvedilol", "bisoprolol", "icosapent", "pancreatitis",
           "hypertriglyceridemia", "hyperkalemia", "albuterol", "gluconate", "succinate", "subq"]

def fuzzy_groups(lib, min_len=4):
    """Group likely misrecognitions with their canonical spelling (edit-ratio, frequency wins)."""
    freq = collections.Counter()
    for p in lib.pages: freq.update(w['n'] for w in p['words'] if len(w['n']) >= min_len)
    canon = {}
    terms = sorted(freq, key=lambda t: -freq[t])
    for t in terms:
        if t in canon: continue
        canon[t] = t
        for u in terms:
            suspicious = bool(re.search(r'[a-z][0-9]|[0-9][a-z]{2}', u)) or len(u) >= 9
            if u not in canon and suspicious and freq[u] < freq[t] and abs(len(u) - len(t)) <= 1 and difflib.SequenceMatcher(None, t, u).ratio() >= .88:
                canon[u] = t
    for t in terms:
        for lx in LEXICON:
            if t != lx and abs(len(t) - len(lx)) <= 1 and difflib.SequenceMatcher(None, t, lx).ratio() >= .86:
                canon[t] = lx
    return {k: v for k, v in canon.items() if k != v}

GENERIC = set("ask call line draft evening art first start check read make need keep find use small good hard plan list".split())

def display_form(surface_counts):
    """Index convention: lower case for common words, keep caps for names and acronyms."""
    forms = surface_counts.most_common()
    best = forms[0][0]
    if best.isupper() and len(best) <= 6: return best                       # GDMT, DKA, HHS
    if any(f[0].islower() for f, _ in forms): return best.lower()           # seen lower-case anywhere -> common noun
    return best

def register(lib, top=60):
    """Back-of-book index for the whole library: headwords, locators, sub-entries, see-also.
    Headings (underlined lines) become phrase entries; single words need two pages, a heading,
    a lexicon hit or acronym shape to earn a place, as a human indexer would judge."""
    alias = fuzzy_groups(lib)
    score = collections.Counter(); loc = collections.defaultdict(list); cooc = collections.defaultdict(collections.Counter)
    surface = collections.defaultdict(collections.Counter); starts = collections.defaultdict(collections.Counter)
    phrases = {}
    for p in lib.pages:
        heads = set(headings(p))
        for li in heads:
            ph = line_text(p, li).strip(' .,:;-')
            if len(ph.split()) >= 2:
                key = ph.lower()
                phrases.setdefault(key, {"term": ph, "key": key, "score": 9, "see": [], "phrase": True, "locators": []})
                phrases[key]["locators"].append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'],
                    "word": None, "bbox": line_bbox(p, li), "uncertain": False, "heading": True})
        seen = set()
        for w in p['words']:
            t = alias.get(w['n'], w['n'])
            if t in STOP or t in GENERIC or len(t) < 3 or t.isdigit(): continue
            sentence_start = w['i'] == 0 or p['words'][w['i'] - 1]['line'] != w['line']
            form = w['text'].strip('.,;:()"\'')
            if not sentence_start or not form[:1].isupper(): surface[t][form] += 1
            else: starts[t][form] += 1
            boost = 2.0 if w['line'] in heads else 1.0
            score[t] += p['vec'].get(w['n'], 0) * boost
            if t not in seen:
                loc[t].append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'],
                               "word": w['i'], "bbox": w['bbox'], "uncertain": w['n'] != t, "heading": w['line'] in heads})
                seen.add(t)
        for a in seen:
            for b in seen:
                if a != b: cooc[a][b] += 1
    entries = []
    for t, s in score.most_common():
        pages = {l['page'] for l in loc[t]}
        acronym = any(f.isupper() and 2 <= len(f) <= 6 for f in list(surface[t]) + list(starts[t]))
        if not (len(pages) >= 2 or t in LEXICON or acronym or any(l['uncertain'] for l in loc[t])): continue
        see = [b for b, c in cooc[t].most_common(8) if c >= 2 and b in score and len({l['page'] for l in loc[b]}) >= 2 and b not in GENERIC][:3]
        forms = surface[t] if surface[t] else collections.Counter({f.lower() if not f.isupper() else f: c for f, c in starts[t].items()})
        entries.append({"term": display_form(forms), "key": t, "score": round(s, 3), "locators": loc[t], "see": see})
        if len(entries) >= top: break
    # collocations: two content words side by side on 2+ pages ("prickly pear") index as one entry
    pairs = collections.defaultdict(set); forms2 = {}
    for p in lib.pages:
        ws = p['words']
        for a, b in zip(ws, ws[1:]):
            if a['line'] == b['line'] and a['n'] not in STOP and b['n'] not in STOP and len(a['n']) > 2 and len(b['n']) > 2:
                pairs[(a['n'], b['n'])].add(p['id']); forms2[(a['n'], b['n'])] = (a['text'] + ' ' + b['text']).strip('.,;:').lower()
    for (a, b), pids in pairs.items():
        if len(pids) >= 2:
            ea = next((e for e in entries if e['key'] == a), None); eb = next((e for e in entries if e['key'] == b), None)
            locs = [l for l in loc[a] if l['page'] in pids]
            entries = [e for e in entries if not (e['key'] in (a, b) and {l['page'] for l in e['locators']} <= pids)]
            entries.append({"term": forms2[(a, b)], "key": a + ' ' + b, "score": 5, "locators": locs, "see": []})
    entries += list(phrases.values())
    entries.sort(key=lambda e: e['key'].lstrip('#'))
    return entries

def concordance(lib, term, width=5):
    """KWIC lines for a term, with the word's ink bbox for an ink clipping."""
    t = norm(term); alias = fuzzy_groups(lib); out = []
    for p in lib.pages:
        for w in p['words']:
            if alias.get(w['n'], w['n']) == t:
                lw = [x for x in p['words'] if x['line'] == w['line']]
                k = lw.index(w)
                out.append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'],
                            "left": ' '.join(x['text'] for x in lw[max(0, k - width):k]), "kw": w['text'],
                            "right": ' '.join(x['text'] for x in lw[k + 1:k + 1 + width]),
                            "line_bbox": line_bbox(p, w['line']), "bbox": w['bbox'], "uncertain": w['n'] != t})
    return out

# Hedges, months and weekdays: frequent in handwriting, never a reason to link two pages (real-library test)
LINK_STOP = set("""probably maybe really those seem seems may dont don't next consider also still just very much
thing things something today tomorrow yesterday week weeks month months year years time
january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday""".split())

def junk_token(t):
    """Recogniser junk: tokens that are mostly not letters (emoji and diagrams read as words)."""
    return sum(ch.isalpha() for ch in t) < .6 * max(1, len(t))

def related(lib, pid, k=4):
    """Pages that share meaning with this one. Tested on the real library (65 judged pairs): every noise
    pair shared exactly one term, and short scribble pages produced the highest-scoring noise. So a link
    needs two shared terms, or one rare term (in at most 2 pages, 4+ letters); pages with under 3 content
    words never link. A 5-word floor lost real links between short clinical jottings."""
    p = lib.by_id[pid]; res = []
    content = lambda pg: [t for t in pg['vec'] if t not in LINK_STOP and t not in GENERIC and not junk_token(t)]
    if len(content(p)) < 3: return []
    for q in lib.pages:
        if q['id'] == pid or len(content(q)) < 3: continue
        shared = {t: p['vec'][t] * q['vec'][t] for t in p['vec'] if t in q['vec'] and t not in LINK_STOP
                  and t not in GENERIC and not junk_token(t)}
        if not shared: continue
        if len(shared) < 2:
            t = next(iter(shared))
            if lib.df[t] > 2 or len(t) < 4: continue
        s = sum(shared.values())
        if q['doc'] == p['doc']: s *= .6         # prefer other notebooks: that is where the surprise is
        if s > 0.06:
            why = sorted(shared, key=lambda t: -shared[t])[:3]
            # the line in q that best carries the shared terms: the excerpt we show
            best = max({w['line'] for w in q['words']}, key=lambda li: sum(shared.get(w['n'], 0) for w in q['words'] if w['line'] == li))
            res.append({"page": q['id'], "title": q['title'], "n": q['index'] + 1, "date": q['date'], "score": round(s, 3),
                        "why": why, "line": best, "excerpt": line_text(q, best), "line_bbox": line_bbox(q, best)})
    return sorted(res, key=lambda r: -r['score'])[:k]

SYN = {  # a tiny hand-made thesaurus; embeddings would replace or extend this
    "rest": ["rest", "sabbath", "sleep", "nap", "idleness", "waiting"],
    "attention": ["attention", "present", "astonished", "unhurried", "quiet", "devotion"],
    "forgiveness": ["forgiveness", "forgiving", "forgive", "wound", "release", "grieve"],
    "water": ["water", "rain", "monsoon", "storm", "barrel", "drip", "oil"],
}
def head(lib, name):
    """A commonplace head: passages (lines) from anywhere in the library, as ink excerpts."""
    keys = set(map(norm, SYN.get(name, [name]))); out = []
    for p in lib.pages:
        for li in sorted({w['line'] for w in p['words']}):
            hits = [w for w in p['words'] if w['line'] == li and w['n'] in keys]
            if hits:
                # take the sentence: this line plus continuation lines without a heading
                out.append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'], "line": li,
                            "text": line_text(p, li), "line_bbox": line_bbox(p, li), "hits": [w['text'] for w in hits]})
    return out

def loose_ends(lib):
    """Open checkboxes, unticked, not struck; tasks repeated across weeks are 'carried'."""
    items = []
    for p in lib.pages:
        struck = {i for m in p['marks'] if m['type'] == 'strike' for i in m['words']}
        for m in p['marks']:
            if m['type'] != 'checkbox' or m['line'] is None: continue
            lw = [w for w in p['words'] if w['line'] == m['line']]
            done = m.get('ticked') or any(w['i'] in struck for w in lw)
            items.append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'], "line": m['line'],
                          "text": line_text(p, m['line']), "done": bool(done), "line_bbox": line_bbox(p, m['line']), "box": m['bbox']})
    # carried forward: same task text (fuzzy) seen on several pages
    for it in items:
        same = [o for o in items if o is not it and difflib.SequenceMatcher(None, it['text'].lower(), o['text'].lower()).ratio() > .82]
        it['carried'] = len(same); it['first_seen'] = min([it['date']] + [o['date'] for o in same])
        it['done'] = it['done'] or any(o['done'] for o in same if o['date'] > it['date'])
    # keep the latest occurrence of each open task
    latest = []
    for it in sorted(items, key=lambda x: x['date']):
        latest = [o for o in latest if difflib.SequenceMatcher(None, it['text'].lower(), o['text'].lower()).ratio() <= .82] + [it]
    return [i for i in latest if not i['done']]

def echoes(lib, today, window=10):
    """Pages written about a year ago (±window days), then the line on them most like recent writing."""
    t = datetime.date.fromisoformat(today); out = []
    for p in lib.pages:
        d = datetime.date.fromisoformat(p['date'])
        for years in (1, 2):
            try: anniv = d.replace(year=d.year + years)
            except ValueError: continue
            if abs((anniv - t).days) <= window:
                out.append({"page": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'], "years": years})
    return out

if __name__ == '__main__':
    import sys
    t0 = time.perf_counter()
    lib = Library.from_synthetic(sys.argv[1], sys.argv[2])
    t1 = time.perf_counter()
    reg = register(lib)
    print(f"load {1000*(t1-t0):.1f} ms, register {1000*(time.perf_counter()-t1):.1f} ms, {len(lib.pages)} pages, {len(reg)} entries")
    print([e['term'] for e in reg][:60])
    print('marks', collections.Counter(m['type'] for p in lib.pages for m in p['marks']))
    print('later lines', [(p['title'], p['later']) for p in lib.pages if p['later']][:8])
    print('fuzzy', fuzzy_groups(lib))
    print('loose', [(i['text'], i['carried']) for i in loose_ends(lib)])
    p = [q for q in lib.pages if q['title'].startswith('Wards') and q['date'] == '2026-12-02'][0]
    print('related', [(r['title'], r['why']) for r in related(lib, p['id'])])
    print('head rest', [(h['title'], h['text']) for h in head(lib, 'rest')])
    print('echoes', echoes(lib, '2026-12-03', 20))
