"""Run the Ocotillo index over the synthetic library and export what the QML mockups show.
Writes OUT/data.json and OUT/ink/*.png (ink clippings and highlighted pages).
Usage: python3 export_mock_data.py out mock/assets
"""
import json, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocotillo_index as oi

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(OUT, 'ink'), exist_ok=True)
lib = oi.Library.from_synthetic(os.path.join(SRC, 'rm-search-index.db'), os.path.join(SRC, 'corpus.json'))
INK = (24, 24, 30); OCHRE = (233, 200, 120)

def clip(page, bbox, name, scale=1.0, pad=14, wash_words=(), width=3.2, row=None):
    """Render the strokes inside bbox as a transparent PNG: the ink clipping."""
    x0, y0, x1, y1 = bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad
    W, H = int((x1 - x0) * scale * 2), int((y1 - y0) * scale * 2)   # 2x for crisp downscale
    img = Image.new('RGBA', (W, H), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    for wi in wash_words:
        b = page['words'][wi]['bbox']
        if b: d.rounded_rectangle([(b[0]-x0-8)*scale*2, (b[1]-y0+6)*scale*2, (b[2]-x0+8)*scale*2, (b[3]-y0+4)*scale*2], radius=10, fill=OCHRE + (255,))
    # only the strokes of words whose box sits in the clip (by stroke id), plus marks fully inside it:
    # neighbouring lines that poke into the box are left out, as a cutting would
    keep = set()
    for w in page['words']:
        b = w['bbox']
        if row is not None:                      # a slanted row's box holds its neighbours: keep the row's own words
            if w['line'] == row: keep |= set(w['strokes'])
        elif b and b[0] >= bbox[0] - 2 and b[2] <= bbox[2] + 2 and (b[1] + b[3]) / 2 >= bbox[1] and (b[1] + b[3]) / 2 <= bbox[3]:
            keep |= set(w['strokes'])
    for sid, pts in page['orphans'].items():
        if all(x0 <= x <= x1 and y0 - 30 <= y <= y1 + 30 for x, y in pts): keep.add(sid)
    for sid, pts in page['strokes'].items():
        if sid in keep:
            d.line([((x - x0) * scale * 2, (y - y0) * scale * 2) for x, y in pts], fill=INK + (255,), width=int(width * scale * 2), joint='curve')
    img = img.resize((W // 2, H // 2), Image.LANCZOS)
    img.save(os.path.join(OUT, 'ink', name)); return {"src": 'ink/' + name, "w": W // 2, "h": H // 2}

def page_png(page, name, wash_words=(), template=None, dim_others=False):
    """The whole page at screen scale with chosen words washed in ochre (the 'lamp')."""
    S = 1620 / 1404
    base = Image.open(os.path.join(SRC, 'pages', page['id'] + '.png')).convert('RGB')
    if wash_words:
        over = Image.new('RGBA', base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(over)
        for wi in wash_words:
            b = page['words'][wi]['bbox']
            d.rounded_rectangle([(b[0]-10)*S, (b[1]+4)*S, (b[2]+10)*S, (b[3]+8)*S], radius=12, fill=OCHRE + (150,))
        base = Image.alpha_composite(base.convert('RGBA'), over)
        # redraw ink on top so the wash sits under the strokes, like a highlighter on paper
        d2 = ImageDraw.Draw(base)
        for wi in wash_words:
            for sid in page['words'][wi]['strokes']:
                pts = page['strokes'].get(sid, [])
                if len(pts) > 1: d2.line([(x*S, y*S) for x, y in pts], fill=INK, width=4, joint='curve')
    base.convert('RGB').save(os.path.join(OUT, 'ink', name)); return 'ink/' + name

def pg(p): return {"id": p['id'], "title": p['title'], "n": p['index'] + 1, "date": p['date'], "key": p['key']}

data = {"pages": [pg(p) for p in lib.pages]}
# Register
reg = oi.register(lib, top=70)
data["register"] = [{"term": e['term'], "see": e['see'],
                     "locators": [{"title": l['title'], "n": l['n'], "date": l['date'], "uncertain": l['uncertain'], "heading": l['heading']} for l in e['locators']]}
                    for e in reg]
# Concordance for one term, with clippings
def conc(term, tag):
    rows = []
    for k, c in enumerate(oi.concordance(lib, term)):
        p = lib.by_id[c['page']]
        wi = next(w['i'] for w in p['words'] if w['bbox'] == c['bbox'])
        rows.append(dict(c, clip=clip(p, c['line_bbox'], f'conc-{tag}-{k}.png', scale=.62, wash_words=[wi])))
    return rows
data["concordance"] = {"pancreatitis": conc('pancreatitis', 'panc'), "attention": conc('attention', 'att')}
# Highlighted page for navigation back to source
tp = next(p for p in lib.pages if p['title'].startswith('Wards') and p['date'] == '2026-07-21')
wi = [w['i'] for w in tp['words'] if w['n'] == 'pancreatitis']
data["source_page"] = dict(pg(tp), png=page_png(tp, 'source-panc.png', wash_words=wi))
# Heads
def head_rows(name):
    rows = []
    for k, h in enumerate(oi.head(lib, name)):
        p = lib.by_id[h['page']]
        rows.append(dict(h, clip=clip(p, h['line_bbox'], f'head-{name}-{k}.png', scale=.6)))
    return rows
data["heads"] = {n: head_rows(n) for n in ['rest', 'attention', 'forgiveness', 'water']}
# Marginalia on the Dec 2 wards page
mp = next(p for p in lib.pages if p['title'].startswith('Wards') and p['date'] == '2026-12-02')
rel = oi.related(lib, mp['id'], k=3)
for k, r in enumerate(rel):
    r['clip'] = clip(lib.by_id[r['page']], r['line_bbox'], f'rel-{k}.png', scale=.55)
# which line on this page carries each connection: anchor for the margin catchword
for r in rel:
    best = max({w['line'] for w in mp['words']}, key=lambda li: sum(1 for w in mp['words'] if w['line'] == li and w['n'] in r['why']))
    r['anchor_y'] = oi.line_bbox(mp, best)[1] * 1620 / 1404
data["margin_page"] = dict(pg(mp), png=page_png(mp, 'margin-page.png'), related=rel)
# Loose ends
le = oi.loose_ends(lib)
for k, it in enumerate(le):
    it['clip'] = clip(lib.by_id[it['page']], [it['box'][0]] + it['line_bbox'][1:], f'loose-{k}.png', scale=.5)
data["loose_ends"] = le
# Echo: a line from a year ago
ep = next(p for p in lib.pages if p['date'] == '2025-12-14')
data["echo"] = dict(pg(ep), text=oi.line_text(ep, 3), clip=clip(ep, oi.line_bbox(ep, 3), 'echo.png', scale=.7))
ep2 = next(p for p in lib.pages if p['date'] == '2025-11-30')
data["echo2"] = dict(pg(ep2), text=oi.line_text(ep2, 1), clip=clip(ep2, oi.line_bbox(ep2, 1), 'echo2.png', scale=.75))
# Thumbnails for contact-sheet search: hits per page as dot positions
hits = []
for p in lib.pages:
    hs = [w for w in p['words'] if w['n'] in ('sleep', 'rest', 'sabbath', 'nap')]
    if hs:
        th = Image.open(os.path.join(SRC, 'pages', p['id'] + '.png')).convert('RGB').resize((324, 432), Image.LANCZOS)
        name = f'thumb-{p["id"][:8]}.png'; th.save(os.path.join(OUT, 'ink', name))
        hits.append(dict(pg(p), thumb='ink/' + name, dots=[[(w['bbox'][0] + w['bbox'][2]) / 2 / 1404, (w['bbox'][1] + w['bbox'][3]) / 2 / 1872] for w in hs],
                         words=[w['text'] for w in hs]))
data["contact"] = hits
# Fuzzy/errata
data["errata"] = [{"read": k, "likely": v} for k, v in oi.fuzzy_groups(lib).items()]
# Marks census, for the 'ink typography' sheet
import collections
data["marks"] = dict(collections.Counter(m['type'] for p in lib.pages for m in p['marks']))
# Reference desk answer citations
cites = []
for k, (d, li) in enumerate([('2026-06-03', 1), ('2025-12-14', 3), ('2026-08-02', 4)]):
    p = next(q for q in lib.pages if q['date'] == d)
    b = oi.line_bbox(p, li)
    cites.append(dict(pg(p), text=oi.line_text(p, li), clip=clip(p, b, f'cite-{k}.png', scale=.55)))
data["cites"] = cites
# A full sample page for 'unread' state
up = next(p for p in lib.pages if p['title'].startswith('Bullet') and p['date'] == '2026-11-30')
data["unread_page"] = dict(pg(up), png=page_png(up, 'unread-page.png'))
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w'), indent=1)
print('exported', len(data['register']), 'register entries,', len(le), 'loose ends,', len(rel), 'related')

# ---- back-matter extras: errata leaf, marked passages, contents, resolved cross-reference
er = []
for k, (bad, good) in enumerate(oi.fuzzy_groups(lib).items()):
    for p in lib.pages:
        for w in p['words']:
            if w['n'] == bad:
                er.append({"read": w['text'], "likely": good, **pg(p), "line": w['line'] + 1,
                           "word_clip": clip(p, w['bbox'], f'err-w-{k}.png', scale=.9, pad=10),
                           "line_clip": clip(p, oi.line_bbox(p, w['line']), f'err-l-{k}.png', scale=.5, wash_words=[w['i']])})
data["errata"] = er
boxed = []
for p in lib.pages:
    for m in p['marks']:
        if m['type'] == 'box' and m['words']:
            li = p['words'][m['words'][0]]['line']
            boxed.append(dict(pg(p), text=oi.line_text(p, li), clip=clip(p, m['bbox'], f'boxed-{len(boxed)}.png', scale=.55, pad=10)))
data["boxed"] = boxed
contents = []
for p in [q for q in lib.pages if q['key'] == 'ward']:
    hs = oi.headings(p)
    if hs: contents.append(dict(pg(p), text=oi.line_text(p, hs[0]), clip=clip(p, oi.line_bbox(p, hs[0]), f'toc-{p["index"]}.png', scale=.55)))
data["contents"] = contents
xp = next(p for p in lib.pages if p['key'] == 'ward' and p['date'] == '2026-07-21')
xl = max(w['line'] for w in xp['words'])
tgt = next(p for p in lib.pages if p['key'] == 'ward' and p['date'] == '2026-02-11')
S = 1620 / 1404
data["xref"] = dict(pg(xp), png=page_png(xp, 'xref-page.png'), line_bbox=[v * S for v in oi.line_bbox(xp, xl)],
                    target=dict(pg(tgt), text=oi.line_text(tgt, 0), clip=clip(tgt, [min(oi.line_bbox(tgt, k)[0] for k in range(3)), oi.line_bbox(tgt, 0)[1], max(oi.line_bbox(tgt, k)[2] for k in range(3)), oi.line_bbox(tgt, 2)[3]], 'xref-target.png', scale=.42)))
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w'), indent=1)
print('extras', len(er), 'errata', len(boxed), 'boxed', len(contents), 'contents')
