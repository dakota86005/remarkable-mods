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
        for i, w in enumerate(rec_words):
            sids = ids[i] if i < len(ids) else []
            pts = [p for s in sids for p in strokes.get(s, [])]
            bbox = None
            if pts:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                bbox = [min(xs), min(ys), max(xs), max(ys)]
            words.append({"i": i, "text": w, "n": norm(w), "line": line_of[i] if i < len(line_of) else 0,
                          "strokes": sids, "bbox": bbox, "order": min((c for a, c in sids), default=0)})
        used = {s for w in words for s in w['strokes']}
        orphans = {k: v for k, v in strokes.items() if k not in used}
        page = {"id": pid, "doc": doc, "title": title, "index": index, "date": date, "key": key,
                "words": words, "text": text, "orphans": orphans, "strokes": strokes}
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

def detect_marks(page):
    """Classify strokes that belong to no recognised word: the reader's own typography."""
    marks = []
    words = [w for w in page['words'] if w['bbox']]
    for sid, pts in page['orphans'].items():
        if len(pts) < 2: continue
        x0, y0, x1, y1 = bbox_of(pts); w, h = x1 - x0, y1 - y0
        closed = math.dist(pts[0], pts[-1]) < max(12, .12 * (w + h))
        over = [wd for wd in words if wd['bbox'][0] < x1 and wd['bbox'][2] > x0]
        if closed and w < 60 and h < 60 and w > 15:
            right = [wd for wd in words if wd['bbox'][0] > x1 and abs((wd['bbox'][1] + wd['bbox'][3]) / 2 - (y0 + y1) / 2) < 30]
            ln = min(right, key=lambda q: q['bbox'][0])['line'] if right else None
            marks.append({"type": "checkbox", "stroke": sid, "bbox": [x0, y0, x1, y1], "line": ln})
        elif closed and w > 80 and h > 30:
            inside = [wd['i'] for wd in words if wd['bbox'][0] >= x0 - 5 and wd['bbox'][2] <= x1 + 5 and wd['bbox'][1] >= y0 - 5 and wd['bbox'][3] <= y1 + 5]
            marks.append({"type": "box", "stroke": sid, "bbox": [x0, y0, x1, y1], "words": inside})
        elif h < 14 and w > 60:
            # flat long stroke: underline if just below words, strike if through their middle
            band = [wd for wd in over if wd['bbox'][1] - 10 < y0 < wd['bbox'][3] + 30]
            if band:
                mid = sum((wd['bbox'][1] + wd['bbox'][3]) / 2 for wd in band) / len(band)
                bottom = max(wd['bbox'][3] for wd in band)
                typ = 'strike' if abs(y0 - mid) < 14 else 'underline' if y0 > mid else 'overline'
                ws = [wd['i'] for wd in band if wd['bbox'][0] >= x0 - 20 and wd['bbox'][2] <= x1 + 20]
                marks.append({"type": typ, "stroke": sid, "bbox": [x0, y0, x1, y1], "words": ws})
        elif w < 70 and h < 60:
            marks.append({"type": "small", "stroke": sid, "bbox": [x0, y0, x1, y1]})
    # ticks: a small open stroke overlapping a checkbox
    for m in marks:
        if m['type'] == 'checkbox':
            bx = m['bbox']
            m['ticked'] = any(o['type'] == 'small' and o['bbox'][0] < bx[2] and o['bbox'][2] > bx[0] and o['bbox'][1] < bx[3] and o['bbox'][3] > bx[1] for o in marks)
    return [m for m in marks if m['type'] != 'small']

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

def related(lib, pid, k=4):
    p = lib.by_id[pid]; res = []
    for q in lib.pages:
        if q['id'] == pid: continue
        shared = {t: p['vec'][t] * q['vec'][t] for t in p['vec'] if t in q['vec']}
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
    latest = {}
    for it in sorted(items, key=lambda x: x['date']):
        latest[it['text'].lower()[:24]] = it
    return [i for i in latest.values() if not i['done']]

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
