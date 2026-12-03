"""E1 real-ink renders (LOCAL ONLY: real notes, never commit or upload).
Builds an Ocotillo Library from the collected real library and renders concordance strips, a contents
page, the loose-ends list and washed source pages into ~/Developer/hwr-research/morning/.
"""
import os, sys, json, glob, collections, datetime, html
R = os.path.expanduser('~/Developer/hwr-research')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))  # ocotillo_index.py
import ocotillo_index as oi
from rmscene import read_tree, scene_items as si
from PIL import Image, ImageDraw

@classmethod
def _m(cls, v):
    o = int.__new__(cls, v); o._value_ = v; o._name_ = f'U{v}'; return o
si.PenColor._missing_ = _m

OUT = os.path.join(R, 'morning'); os.makedirs(os.path.join(OUT, 'ink'), exist_ok=True)
INK = (24, 24, 30); OCHRE = (0xec, 0xd1, 0x93)
HWR_LAB = 'f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f'   # disposable test notebook: not part of the real library

def walk(g, out, anchored=False):
    for it in g.children.sequence_items():
        v = it.value
        if isinstance(v, si.Group):
            a = getattr(v, 'anchor_id', None); has = a is not None and getattr(a, 'value', None) is not None
            walk(v, out, anchored or has)
        elif isinstance(v, si.Line) and not anchored: out[(it.item_id.part1, it.item_id.part2)] = [(p.x, p.y) for p in v.points]
    return out

def page_order(doc):
    c = glob.glob(os.path.join(R, '*', doc + '.content'))
    if not c: return {}, {}
    cp = json.load(open(c[0])).get('cPages', {}).get('pages', [])
    cp = [p for p in cp if not p.get('deleted')]
    cp.sort(key=lambda p: p.get('idx', {}).get('value', ''))
    return {p['id']: i for i, p in enumerate(cp)}, {p['id']: p.get('modifed') for p in cp}

con = oi.open_native(os.path.join(R, 'rm-search-index.db'))
lib = oi.Library(); skipped = collections.Counter()
for doc, pid, text, ws in con.execute("select entryId, pageId, handwrittenText, wordStrokes from search where type=1"):
    if doc == HWR_LAB: skipped['hwr_lab'] += 1; continue
    rm = None
    for base in ('docs', 'allrm'):
        c = glob.glob(os.path.join(R, base, '**', doc, pid + '.rm'), recursive=True)
        if c: rm = c[0]; break
    if not rm: skipped['no_rm'] += 1; continue
    strokes = walk(read_tree(open(rm, 'rb')).root, {})
    mp = glob.glob(os.path.join(R, '*', doc + '.metadata')); meta = json.load(open(mp[0])) if mp else {}
    order, mod = page_order(doc)
    ms = mod.get(pid) or meta.get('lastModified') or '0'
    date = datetime.datetime.utcfromtimestamp(int(ms) / 1000).date().isoformat()
    lib.add_page(doc, pid, text or '', ws or '', strokes, meta.get('visibleName', '?'), order.get(pid, 0), date)
lib.finish()
print('pages', len(lib.pages), dict(skipped), file=sys.stderr)

def clip(page, bbox, name, scale=1.0, pad=14, wash_words=(), width=3.2, row=None):
    """export_mock_data.clip, wash colour #ecd193. With row=, keep only that ink row's words: on slanted
    writing the row's axis-aligned box also contains words of the rows above and below."""
    x0, y0, x1, y1 = bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad
    W, H = int((x1 - x0) * scale * 2), int((y1 - y0) * scale * 2)
    img = Image.new('RGBA', (W, H), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    for wi in wash_words:
        b = page['words'][wi]['bbox']
        if b: d.rounded_rectangle([(b[0]-x0-8)*scale*2, (b[1]-y0+6)*scale*2, (b[2]-x0+8)*scale*2, (b[3]-y0+4)*scale*2], radius=10, fill=OCHRE + (255,))
    keep = set()
    for w in page['words']:
        b = w['bbox']
        if row is not None:
            if w['line'] == row: keep |= set(w['strokes'])
        elif b and b[0] >= bbox[0] - 2 and b[2] <= bbox[2] + 2 and (b[1] + b[3]) / 2 >= bbox[1] and (b[1] + b[3]) / 2 <= bbox[3]:
            keep |= set(w['strokes'])
    for sid, pts in page['orphans'].items():
        if all(x0 <= x <= x1 and y0 - 30 <= y <= y1 + 30 for x, y in pts): keep.add(sid)
    for sid, pts in page['strokes'].items():
        if sid in keep and len(pts) > 1:
            d.line([((x - x0) * scale * 2, (y - y0) * scale * 2) for x, y in pts], fill=INK + (255,), width=int(width * scale * 2), joint='curve')
    img = img.resize((max(1, W // 2), max(1, H // 2)), Image.LANCZOS)
    img.save(os.path.join(OUT, 'ink', name)); return 'ink/' + name

def page_png(page, name, wash_words=()):
    """The page drawn from its own strokes (no template), 1404 wide, hit words washed under the ink."""
    # Paper Pro pages are 1620 x 2160 with x centred on 0; grow the canvas if ink goes past the edge
    S = 1.0
    xs = [x for s in page['strokes'].values() for x, _ in s] or [0]; ys = [y for s in page['strokes'].values() for _, y in s] or [0]
    half = max(810, int(max(-min(xs), max(xs)) + 40)); Hp = max(2160, int(max(ys) + 60))
    img = Image.new('RGB', (2 * half, Hp), 'white'); d = ImageDraw.Draw(img)
    X = lambda x: x + half
    for wi in wash_words:
        b = page['words'][wi]['bbox']
        if b: d.rounded_rectangle([X(b[0] - 10), (b[1] + 4) * S, X(b[2] + 10), (b[3] + 8) * S], radius=12, fill=OCHRE)
    for pts in page['strokes'].values():
        if len(pts) > 1: d.line([(X(x), y * S) for x, y in pts], fill=INK, width=4, joint='curve')
    img.save(os.path.join(OUT, 'ink', name)); return 'ink/' + name

E = html.escape
parts = []
# (a) concordance strips: 3 ordinary words with >= 4 occurrences, preferring words spread over several pages
cnt = collections.Counter(); pages_of = collections.defaultdict(set)
for p in lib.pages:
    for w in p['words']:
        if w['n'] not in oi.STOP and len(w['n']) >= 4 and w['n'].isalpha() and w['bbox']:
            cnt[w['n']] += 1; pages_of[w['n']].add(p['id'])
cands = sorted([t for t, c in cnt.items() if c >= 3], key=lambda t: (-cnt[t], -len(pages_of[t])))  # only one ordinary word reaches 4 here
terms = cands[:3]
conc_meta = []
parts.append('<h2>(a) Concordance strips</h2>')
for ti, t in enumerate(terms):
    rows = oi.concordance(lib, t)
    parts.append(f'<h3>{E(t)} <small>{len(rows)} hits on {len(pages_of[t])} pages</small></h3><div class="strips">')
    for k, c in enumerate(rows):
        p = lib.by_id[c['page']]
        if not c['line_bbox'] or not c['bbox']: continue
        wi = next(w['i'] for w in p['words'] if w['bbox'] == c['bbox'])
        src = clip(p, c['line_bbox'], f'conc-{ti}-{k}.png', scale=.5, wash_words=[wi], row=p['words'][wi]['line'])
        parts.append(f'<figure><img src="{src}"><figcaption>{E(p["title"])} · p{p["index"]+1} · {p["date"]}{" · uncertain" if c["uncertain"] else ""}</figcaption></figure>')
    parts.append('</div>'); conc_meta.append((t, rows))

# (b) contents page for the notebook with the most headings
by_doc = collections.defaultdict(list)
for p in lib.pages: by_doc[p['doc']].append(p)
nh = {d: sum(len(oi.headings(p)) for p in ps) for d, ps in by_doc.items()}
best_doc = max(nh, key=nh.get)
ps = sorted(by_doc[best_doc], key=lambda p: p['index'])
parts.append(f'<h2>(b) Contents: {E(ps[0]["title"])} <small>{nh[best_doc]} headings on {len(ps)} indexed pages</small></h2><table class="toc">')
n_head = 0
for p in ps:
    for li in oi.headings(p):
        b = oi.line_bbox(p, li)
        if not b: continue
        src = clip(p, b, f'toc-{n_head}.png', scale=.45, row=li); n_head += 1
        parts.append(f'<tr><td><img src="{src}"></td><td class="dots"></td><td class="pn">{p["index"]+1}</td></tr>')
parts.append('</table>')

# (c) loose ends: open checkboxes with the line cut out
le = oi.loose_ends(lib)   # rows come from oi.assign_rows (recogniser lines split into ink rows)
parts.append(f'<h2>(c) Loose ends <small>{len(le)} open</small></h2><div class="strips">')
for k, it in enumerate(le):
    p = lib.by_id[it['page']]
    if not it['line_bbox']: continue
    src = clip(p, [min(it['box'][0], it['line_bbox'][0])] + it['line_bbox'][1:], f'loose-{k}.png', scale=.5)
    car = f' · carried ×{it["carried"]+1} since {it["first_seen"]}' if it['carried'] else ''
    parts.append(f'<figure><img src="{src}"><figcaption>{E(p["title"])} · p{p["index"]+1} · {p["date"]}{car}</figcaption></figure>')
parts.append('</div>')

# (d) two source pages with the hit washed: the two pages with most hits for the concordance terms
src_pages = []
for t, rows in conc_meta:
    for c in rows:
        if c['bbox'] and c['page'] not in [s[0] for s in src_pages]: src_pages.append((c['page'], t))
src_pages = src_pages[:2]
parts.append('<h2>(d) Source pages, hits washed</h2><div class="pages">')
for k, (pid, t) in enumerate(src_pages):
    p = lib.by_id[pid]; wis = [w['i'] for w in p['words'] if w['n'] == t and w['bbox']]
    src = page_png(p, f'source-{k}.png', wash_words=wis)
    parts.append(f'<figure><img src="{src}"><figcaption>{E(p["title"])} · p{p["index"]+1} · “{E(t)}” ×{len(wis)}</figcaption></figure>')
parts.append('</div>')

page = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Ocotillo — real ink (local only)</title>
<style>body{{font:15px/1.4 Georgia,serif;background:#faf8f3;color:#222;max-width:1100px;margin:2em auto;padding:0 1em}}
h2{{border-bottom:1px solid #ccc;margin-top:2em}} small{{color:#888;font-size:.75em;font-weight:normal}}
.strips figure{{margin:.4em 0;padding:.3em .6em;background:#fff;border:1px solid #eee}} figcaption{{font-size:12px;color:#777}}
.strips img{{max-width:100%}} table.toc{{width:100%;border-collapse:collapse}} .toc td{{padding:.2em 0;vertical-align:bottom}}
.toc .dots{{border-bottom:1px dotted #aaa;width:100%}} .toc .pn{{padding-left:.6em;font-variant-numeric:oldstyle-nums}}
.toc img{{max-height:60px}} .pages{{display:flex;gap:1em;flex-wrap:wrap}} .pages figure{{flex:1;min-width:320px;margin:0}}
.pages img{{width:100%;border:1px solid #ddd;background:#fff}}</style></head><body>
<h1>Ocotillo — rendered from the real library <small>local only · {datetime.date.today()}</small></h1>
{"".join(parts)}</body></html>'''
open(os.path.join(OUT, 'index.html'), 'w').write(page)
print(json.dumps({"pages": len(lib.pages), "skipped": dict(skipped), "conc_terms": len(terms), "conc_hits": [len(r) for _, r in conc_meta],
                  "toc_headings": n_head, "toc_pages": len(ps), "loose_ends": len(le), "source_pages": len(src_pages)}))
