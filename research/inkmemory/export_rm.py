"""Turn your own notebooks into labelled training words. Runs on the Mac; output stays local.

reMarkable's search index stores, for every recognised word, the ids of the strokes that make
it up (wordStrokes). We pair each word's text with those strokes from the page's .rm file.

  python export_rm.py --db ~/Developer/hwr-research/rm-search-index.db \
      --rm ~/Developer/hwr-research/allrm ~/Developer/hwr-research/docs \
      --meta ~/Developer/hwr-research/allmeta --out data/mine.jsonl

Needs rmscene (pip install rmscene). Prints counts only, never note text.
"""
import argparse, glob, json, os, sqlite3
from ink import assign_lines
from rmscene import read_tree, scene_items as si


@classmethod
def _unknown_colour(cls, v):  # Paper Pro colours newer than rmscene's enum
    o = int.__new__(cls, v); o._value_ = v; o._name_ = f'U{v}'; return o
si.PenColor._missing_ = _unknown_colour


def parse_word_strokes(ws):
    """'1:120;3,|1:123;2,|' -> [[(1,120),(1,121),(1,122)], [(1,123),(1,124)]]"""
    out = []
    for entry in (ws[:-1] if ws.endswith('|') else ws).split('|'):
        ids = []
        for run in filter(None, entry.split(',')):
            a, rest = run.split(':'); c, n = rest.split(';')
            ids += [(int(a), int(c) + k) for k in range(int(n))]
        out.append(ids)
    return out


def load_lines(rm):
    pts, anchored = {}, False
    def walk(g):
        nonlocal anchored
        for it in g.children.sequence_items():
            v = it.value
            if isinstance(v, si.Group):
                if getattr(getattr(v, 'anchor_id', None), 'value', None) is not None: anchored = True
                walk(v)
            elif isinstance(v, si.Line):
                pts[(it.item_id.part1, it.item_id.part2)] = v.points
    with open(rm, 'rb') as f:
        walk(read_tree(f).root)
    return pts, anchored


def page_order(meta_dirs, doc, page):
    """(document created/modified time, page index) so pages sort roughly by when written."""
    t, idx = 0, 0
    for d in meta_dirs:
        m = os.path.join(d, doc + '.metadata'); c = os.path.join(d, doc + '.content')
        if os.path.exists(m):
            md = json.load(open(m)); t = int(md.get('createdTime') or md.get('lastModified') or 0)
        if os.path.exists(c):
            cd = json.load(open(c))
            ids = [p.get('id') for p in cd.get('cPages', {}).get('pages', [])] or cd.get('pages', [])
            if page in ids: idx = ids.index(page)
    return t, idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True)
    ap.add_argument('--rm', nargs='+', required=True, help='folders holding <doc>/<page>.rm')
    ap.add_argument('--meta', nargs='*', default=[])
    ap.add_argument('--out', required=True)
    ap.add_argument('--only-doc', help='export just this document (e.g. the copybook)')
    ap.add_argument('--exclude-doc', nargs='*', default=[], help='leave these documents out (e.g. the copybook)')
    a = ap.parse_args()
    con = sqlite3.connect(f'file:{os.path.expanduser(a.db)}?mode=ro&immutable=1', uri=True)
    skipped, rows = {}, []
    bump = lambda k: skipped.__setitem__(k, skipped.get(k, 0) + 1)
    for doc, page, text, ws in con.execute(
            "select entryId, pageId, handwrittenText, wordStrokes from search where type=1"):
        if (a.only_doc and doc != a.only_doc) or doc in a.exclude_doc: bump('filtered_doc'); continue
        rm = next((c for d in a.rm for c in glob.glob(os.path.join(os.path.expanduser(d), '**', doc, page + '.rm'),
                                                     recursive=True)), None)
        if not rm: bump('no_rm'); continue
        pts, anchored = load_lines(rm)
        if anchored: bump('anchored_page'); continue
        order = page_order([os.path.expanduser(d) for d in a.meta], doc, page)
        page_rows = []
        for wi, (w, ids) in enumerate(zip((text or '').split(), parse_word_strokes(ws or ''))):
            if not ids or any(s not in pts for s in ids): bump('missing_strokes'); continue
            strokes = [[[round(p.x, 2), round(p.y, 2), round(p.pressure / 255, 3)] for p in pts[s]]
                       for s in sorted(set(ids), key=lambda s: (s[1], s[0]))]
            page_rows.append({'text': w, 'strokes': strokes, 'src': 'rm', 'doc': doc, 'page': page,
                              'order': order[0] * 1000 + order[1], 'word': wi})
        assign_lines(page_rows)  # line, line_pos, line_h, line_mid
        rows += page_rows
    with open(a.out, 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    print(f'{len(rows)} words from {len({r["page"] for r in rows})} pages; skipped {skipped}')


if __name__ == '__main__':
    main()
