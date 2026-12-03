"""Verify the word->stroke mapping on REAL notebooks, printing only aggregate numbers (no note text).
Usage: python3 verify_real.py ~/Developer/hwr-research   (needs rmscene, Pillow; ocotillo_index.py beside it)
Also writes proof images to <dir>/proof/ (LOCAL ONLY, real ink: never upload or commit).
"""
import os, sys, json, glob, time, statistics, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocotillo_index as oi
from rmscene import read_tree, read_blocks
from rmscene import scene_items as si

# rmscene 0.8.0 knows PenColor 0..13; Paper Pro also writes 14, 15 (highlighter shades). Keep them.
@classmethod
def _missing_(cls, value):
    obj = int.__new__(cls, value); obj._value_ = value; obj._name_ = f"UNKNOWN_{value}"; return obj
si.PenColor._missing_ = _missing_

R = os.path.expanduser(sys.argv[1])
ANCH = [0]
def walk(group, out, anchored=False):
    for it in group.children.sequence_items():
        v = it.value
        if isinstance(v, si.Group):
            a = getattr(v, 'anchor_id', None)
            has = a is not None and getattr(a, 'value', None) is not None
            if has: ANCH[0] += 1
            walk(v, out, anchored or has)
        elif isinstance(v, si.Line) and not anchored: out[(it.item_id.part1, it.item_id.part2)] = v
        elif isinstance(v, si.Line): out.setdefault('__anchored__', []).append((it.item_id.part1, it.item_id.part2))
    return out

def load_rm(path):
    with open(path, 'rb') as f: tree = read_tree(f)
    ANCH[0] = 0
    out = walk(tree.root, {})
    anchored = out.pop('__anchored__', [])
    return out, anchored

def author_block(path):
    try:
        with open(path, 'rb') as f:
            for b in read_blocks(f):
                if type(b).__name__ == 'AuthorIdsBlock': return {k: str(v) for k, v in b.author_uuids.items()}
    except Exception as e: return {'err': str(e)[:60]}
    return {}

t0 = time.perf_counter()
con = oi.open_native(os.path.join(R, 'rm-search-index.db'))
rows = con.execute("select entryId, pageId, handwrittenText, wordStrokes from search where type=1").fetchall()
lib = oi.Library(); stats = collections.Counter(); per_page = []
tools = collections.Counter(); authors_seen = collections.Counter(); later_lines = 0
PROOF = os.environ.get('PROOF_DIR', os.path.join(R, 'proof')); os.makedirs(PROOF, exist_ok=True)
for doc, pid, text, ws in rows:
    rm = None
    for base in ('docs', 'allrm'):
        c = glob.glob(os.path.join(R, base, '**', doc, pid + '.rm'), recursive=True) + glob.glob(os.path.join(R, base, doc, pid + '.rm'))
        if c: rm = c[0]; break
    meta = {}
    mp = glob.glob(os.path.join(R, '*', doc + '.metadata'))
    if mp: meta = json.load(open(mp[0]))
    if not rm: stats['page_rm_missing'] += 1; continue
    lines, anchored_ids = load_rm(rm)
    if anchored_ids:
        # ink anchored to typed text needs the text layout to place; skip its geometry, count it
        stats['pages_with_text_anchored_ink'] += 1; stats['anchored_strokes'] += len(anchored_ids)
    for l in lines.values(): tools[str(l.tool).split('.')[-1]] += 1
    ab = author_block(rm); authors_seen[len(ab)] += 1
    strokes = {k: [(p.x, p.y) for p in l.points] for k, l in lines.items()}
    ids = oi.parse_word_strokes(ws or '')
    ref = [s for w in ids for s in w]
    anch = set(anchored_ids)
    found = sum(1 for s in ref if s in strokes or s in anch)
    stats['ids_referenced'] += len(ref); stats['ids_found'] += found
    stats['words'] += len(ids); stats['words_all_found'] += sum(1 for w in ids if w and all(s in strokes for s in w))
    stats['strokes_on_pages'] += len(strokes)
    lib.add_page(doc, pid, text or '', ws or '', strokes, meta.get('visibleName', '?'), 0, '2026-01-01')
    p = lib.pages[-1]
    # line coherence: words the recogniser put on one text line should share a baseline band
    spreads = []
    for li in {w['line'] for w in p['words']}:
        ys = [(w['bbox'][1] + w['bbox'][3]) / 2 for w in p['words'] if w['line'] == li and w['bbox']]
        hs = [w['bbox'][3] - w['bbox'][1] for w in p['words'] if w['line'] == li and w['bbox']]
        if len(ys) > 1 and hs: spreads.append((max(ys) - min(ys)) / (statistics.median(hs) or 1))
    # reading order vs writing order
    orders = [w['order'] for w in p['words'] if w['strokes']]
    inversions = sum(1 for a, b in zip(orders, orders[1:]) if b < a)
    later_lines += len(p['later'])
    per_page.append({"words": len(ids), "found%": round(100 * found / max(1, len(ref))), "lines": len({w['line'] for w in p['words']}),
                     "line_spread_med": round(statistics.median(spreads), 2) if spreads else None,
                     "order_inversions": inversions, "orphans": len(p['orphans']),
                     "marks": dict(collections.Counter(m['type'] for m in p['marks'])), "authors": len(ab),
                     "absorbed_rules": len(p['absorbed']), "anchored": len(anchored_ids), "H": round(p['H'])})
    # proof image: page ink grey, every word box outlined, one random word washed (LOCAL ONLY)
    try:
        from PIL import Image, ImageDraw
        xs = [x for s in strokes.values() for x, _ in s] or [0]; ys = [y for s in strokes.values() for _, y in s] or [0]
        ox, oy = min(xs) - 40, min(ys) - 40
        W, H = int(max(xs) - ox + 80), int(max(ys) - oy + 80)
        if W * H < 40_000_000:
            img = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(img)
            for w in p['words']:
                if w['bbox']:
                    b = w['bbox']; d.rectangle([b[0]-ox, b[1]-oy, b[2]-ox, b[3]-oy], outline=(220, 170, 60), width=3)
            for s in strokes.values():
                if len(s) > 1: d.line([(x-ox, y-oy) for x, y in s], fill=(30, 30, 30), width=3)
            for m in p['marks']:
                b = m['bbox']; d.rectangle([b[0]-ox, b[1]-oy, b[2]-ox, b[3]-oy], outline=(70, 120, 200), width=4)
            img.save(os.path.join(PROOF, f'{doc[:8]}-{pid[:8]}.png'))
    except Exception as e:
        stats['proof_err'] += 1
t_load = time.perf_counter() - t0
lib.finish()
t1 = time.perf_counter(); reg = oi.register(lib); t_reg = time.perf_counter() - t1
t2 = time.perf_counter(); le = oi.loose_ends(lib); t_le = time.perf_counter() - t2
t3 = time.perf_counter()
for q in ['a*', 'the', 'pt', 'meet*']:
    con.execute("select rowid from search where search match ?", (q,)).fetchall()
t_fts = (time.perf_counter() - t3) / 4
print(json.dumps({"pages": len(rows), "stats": dict(stats), "tools": dict(tools), "author_blocks(n_authors:pages)": dict(authors_seen),
                  "later_lines_total": later_lines, "register_entries": len(reg), "open_checkbox_tasks": len(le),
                  "marks_total": dict(collections.Counter(m['type'] for p in lib.pages for m in p['marks'])),
                  "timing_ms": {"load_parse_all": round(t_load * 1000), "register": round(t_reg * 1000), "loose_ends": round(t_le * 1000), "fts_query_avg": round(t_fts * 1000, 2)},
                  "per_page": per_page}, indent=0))
