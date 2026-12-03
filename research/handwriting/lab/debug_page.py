"""Debug one real page's mark detection, printing only geometry ratios and glyph tokens (never note text).
Usage: debug_page.py <abs path to rm-search-index.db> <entryId prefix8> <pageId prefix8> <root dir holding <entryId>/<pageId>.rm>
Pass the db as an absolute path: the immutable=1 URI form in open_native returns nothing for relative paths.
"""
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocotillo_index as oi
from rmscene import read_tree
from rmscene import scene_items as si
@classmethod
def _m(cls, v):
    o = int.__new__(cls, v); o._value_ = v; o._name_ = f'U{v}'; return o
si.PenColor._missing_ = _m
db, doc, pg = sys.argv[1], sys.argv[2], sys.argv[3]
con = oi.open_native(db)
e, p, text, ws = con.execute("select entryId,pageId,handwrittenText,wordStrokes from search where substr(entryId,1,8)=? and substr(pageId,1,8)=?", (doc, pg)).fetchone()
rm = glob.glob(f'{sys.argv[4]}/**/{e}/{p}.rm', recursive=True)[0]
def walk(g, out):
    for it in g.children.sequence_items():
        v = it.value
        if isinstance(v, si.Group): walk(v, out)
        elif isinstance(v, si.Line): out[(it.item_id.part1, it.item_id.part2)] = [(q.x, q.y) for q in v.points]
    return out
strokes = walk(read_tree(open(rm, 'rb')).root, {})
lib = oi.Library(); lib.add_page(e, p, text or '', ws or '', strokes, '?', 0, '2026-01-01'); P = lib.pages[-1]
H = P['H']; print('H', H, 'words', len(P['words']), 'orphans', len(P['orphans']), 'absorbed', len(P['absorbed']))
for w in P['words']:
    if not any(ch.isalnum() for ch in w['text']):
        b = w['bbox']; print('glyph token', repr(w['text']), 'bbox wh', b and (round(b[2]-b[0]), round(b[3]-b[1])), 'nstrokes', len(w['strokes']))
for sid, pts in P['orphans'].items():
    b = oi.bbox_of(pts); w, h = b[2]-b[0], b[3]-b[1]
    print('orphan', sid, 'w/H %.2f h/H %.2f L/H %.2f' % (w/H, h/H, oi.ink_length(pts)/H))
for w in P['words']:
    for s in w['strokes']:
        if s in strokes:
            b = oi.bbox_of(strokes[s]); sw, sh = b[2]-b[0], b[3]-b[1]
            if sw > 3*H or sh > 3*H: print('big in-word stroke word#%d sw/H %.2f sh/H %.2f absorbed=%s' % (w['i'], sw/H, sh/H, s in P['absorbed']))
print('marks', [(m['type'], m.get('ticked')) for m in P['marks']])
