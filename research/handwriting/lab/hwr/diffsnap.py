import sqlite3, sys, json, difflib
ID = 'f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f'
def load(p):
    c = sqlite3.connect(f'file:{p}?mode=ro&immutable=1', uri=True)
    g = c.execute('select value from generation').fetchone()[0]; n = c.execute('select count(*) from search').fetchone()[0]
    rows = {r[0]: dict(zip(('pageId','handwrittenText','wordStrokes','title','tags','digitalText'), r)) for r in
            c.execute('select pageId, handwrittenText, wordStrokes, title, tags, digitalText from search where entryId=?', (ID,))}
    return g, n, rows
def strokeset(ws):
    import re
    return set(re.findall(r'\d+:\d+', ws or ''))
a, b = sys.argv[1], sys.argv[2]
ga, na, ra = load(a); gb, nb, rb = load(b)
print(f'generation {ga} -> {gb}; total rows {na} -> {nb}; HWR Lab rows {len(ra)} -> {len(rb)}')
print('new pageIds:', sorted(set(rb) - set(ra))); print('removed pageIds:', sorted(set(ra) - set(rb)))
for pid in sorted(set(ra) | set(rb)):
    x, y = ra.get(pid, {}), rb.get(pid, {})
    if x == y: print(f'page {pid[:8]}: unchanged'); continue
    print(f'--- page {pid[:8]}')
    for k in ('title', 'tags', 'digitalText'):
        if x.get(k) != y.get(k): print(f'  {k}: {x.get(k)!r} -> {y.get(k)!r}')
    if x.get('handwrittenText') != y.get('handwrittenText'):
        for l in difflib.unified_diff((x.get('handwrittenText') or '').splitlines(), (y.get('handwrittenText') or '').splitlines(), lineterm='', n=0):
            print('  text', l)
    sa, sb = strokeset(x.get('wordStrokes')), strokeset(y.get('wordStrokes'))
    if x.get('wordStrokes') != y.get('wordStrokes'):
        print(f'  wordStrokes: {len(sa)} -> {len(sb)} ids; removed {len(sa-sb)}; added {len(sb-sa)}; sample added {sorted(sb-sa)[:8]}; sample removed {sorted(sa-sb)[:8]}')
# duplicated-page check: any two HWR Lab pages sharing stroke ids
pages = list(rb.items())
for i in range(len(pages)):
    for j in range(i+1, len(pages)):
        s1, s2 = strokeset(pages[i][1]['wordStrokes']), strokeset(pages[j][1]['wordStrokes'])
        t1, t2 = pages[i][1]['handwrittenText'], pages[j][1]['handwrittenText']
        jac = len(s1 & s2) / max(1, len(s1 | s2))  # ids are per-page CRDT counters, so small overlap is normal
        if jac > .5 or (t1 and t1 == t2):
            print(f'possible duplicate: pages {pages[i][0][:8]} & {pages[j][0][:8]}: stroke-id Jaccard {jac:.2f}, identical text {t1 == t2}')
