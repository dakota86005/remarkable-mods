"""Check the C helper's derived index against the Python prototype, page by page and word by word.

    python3 compare_derived.py <derived.db> <native copy.db> <corpus.json | --rm ROOT>

Synthetic library: pass corpus.json (strokes come from it, as the mockups use).
Real library (on the Mac only): pass --rm ROOT; strokes are read from the .rm files with rmscene
(same walk as lab/verify_real.py), anchored ink skipped. Prints aggregate numbers only, never note text.
"""
import json, os, sqlite3, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'lab'))
import ocotillo_index as oi

derived, native, src = sys.argv[1], sys.argv[2], sys.argv[3]
def load_rm(path):
    """Visible pen strokes of a page, keyed by CRDT id; ink in groups anchored to typed text is left out."""
    from rmscene import read_tree, scene_items as si
    if not getattr(si.PenColor, '_oco_patched', False):   # Paper Pro writes colours rmscene 0.8.0 lacks
        def _missing_(cls, value):
            obj = int.__new__(cls, value); obj._value_ = value; obj._name_ = f"UNKNOWN_{value}"; return obj
        si.PenColor._missing_ = classmethod(_missing_); si.PenColor._oco_patched = True
    def walk(group, out, anchored=False):
        for it in group.children.sequence_items():
            v = it.value
            if isinstance(v, si.Group):
                a = getattr(v, 'anchor_id', None)
                walk(v, out, anchored or (a is not None and getattr(a, 'value', None) is not None))
            elif isinstance(v, si.Line) and not anchored:
                out[(it.item_id.part1, it.item_id.part2)] = [(p.x, p.y) for p in v.points]
        return out
    with open(path, 'rb') as f: return walk(read_tree(f).root, {})

if src == '--rm':
    root = sys.argv[4]; lib = oi.Library()
    con = oi.open_native(native)
    for doc, pid, text, ws in con.execute("select entryId, pageId, handwrittenText, wordStrokes from search where type=1"):
        path = os.path.join(root, doc, pid + '.rm')
        if not os.path.exists(path): continue
        strokes = load_rm(path)
        lib.add_page(doc, pid, text or '', ws or '', strokes, doc, 0, '', '')
else:
    lib = oi.Library.from_synthetic(native, src)

d = sqlite3.connect(f'file:{derived}?mode=ro', uri=True)
pages = words = row_diff = box_missing = box_diff = norm_diff = H_diff = 0; worst = 0.0
marks_py = marks_c = mark_diff = 0; types = {}
for p in lib.pages:
    r = d.execute("select pid, H from pages where page=?", (p['id'],)).fetchone()
    if not r: print('missing page in derived index'); continue
    pages += 1
    if abs(r[1] - p['H']) > 0.01: H_diff += 1
    cw = d.execute("select i, row, norm, x0, y0, x1, y1 from words where pid=? order by i", (r[0],)).fetchall()
    for w, c in zip(p['words'], cw):
        words += 1
        if w['line'] != c[1]: row_diff += 1
        if w['n'] != c[2]: norm_diff += 1
        if (w['bbox'] is None) != (c[3] is None): box_missing += 1
        elif w['bbox']:
            e = max(abs(a - b) for a, b in zip(w['bbox'], c[3:7])); worst = max(worst, e)
            if e > 0.1: box_diff += 1
    # marks: same order, type, box, row, tick state and words
    pm = [m for m in p['marks']]
    cm = d.execute("select type, x0, y0, x1, y1, line, ticked, words from marks where pid=? order by k", (r[0],)).fetchall()
    marks_py += len(pm); marks_c += len(cm)
    for m in pm: types[m['type']] = types.get(m['type'], 0) + 1
    if len(pm) != len(cm): mark_diff += abs(len(pm) - len(cm))
    for m, c in zip(pm, cm):
        same = (m['type'] == c[0] and max(abs(a - b) for a, b in zip(m['bbox'], c[1:5])) <= 0.1
                and (m.get('line') if m['type'] == 'checkbox' else -1) == c[5]
                and (bool(m.get('ticked')) if m['type'] == 'checkbox' else False) == bool(c[6])
                and list(m.get('words', [])) == [int(x) for x in c[7].split(',') if x])
        mark_diff += not same
print(json.dumps({"marks_python": marks_py, "marks_c": marks_c, "mark_diff": mark_diff, "types": types}))
print(json.dumps({"pages": pages, "words": words, "H_diff": H_diff, "row_diff": row_diff, "norm_diff": norm_diff,
                  "box_presence_diff": box_missing, "box_diff_gt_0.1": box_diff, "max_box_err": round(worst, 4)}))
