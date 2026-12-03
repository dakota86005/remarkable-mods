"""Check the helper's Register (register.c) against the derived index it was built from.

    python3 check_register.py <ocohelper binary> <derived.db> [--print]

Structural checks, each recomputed here from the tables (words, rows, errata, chits, concepts):
  - the header's counts add up, entries come in index order (word by word, case and leading signs ignored)
    and no term is printed twice;
  - a word entry's pages are exactly the pages where the word was written (a likely misreading counting as
    its reading), in notebook order, with the dagger only where every occurrence there was misread;
  - a heading entry's pages hold an underlined row with that text;
  - every concept with a hit has an entry, and every "see" and "see also" names an entry, and each
    see-also name opens the concept or word it names;
  - letters and their offsets agree with `register <letter>`.
--print typesets the whole index as text (synthetic data only). Prints counts only otherwise.
"""
import json, os, re, sqlite3, subprocess, sys
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'lab'))
from ocotillo_index import norm                     # noqa: E402  (the same folding as pagegeom.c oc_norm)

exe, derived = sys.argv[1], sys.argv[2]
out = subprocess.run([exe, 'q', derived, 'register', 'all'], capture_output=True, text=True, check=True).stdout.splitlines()
head, entries = json.loads(out[0]), [json.loads(l) for l in out[1:]]
db = sqlite3.connect(derived)
fails = []
def check(ok, what):
    if not ok: fails.append(what)

# ---- header, order, uniqueness
check(head['entries'] == len(entries) == sum(head['letters'].values()), 'header counts')
def sortkey(t):
    t = t.lower(); s = re.sub(r'^[^a-z0-9\x80-￿]+', '', t); return s or t
keys = [sortkey(e['term']) for e in entries]
check(all(a <= b for a, b in zip(keys, keys[1:])), 'index order')
terms = [e['term'].lower() for e in entries]
check(len(set(terms)) == len(terms), 'a term printed twice: ' + str([t for t in set(terms) if terms.count(t) > 1][:5]))
for L, n in head['letters'].items():
    got = subprocess.run([exe, 'q', derived, 'register', L], capture_output=True, text=True).stdout.splitlines()
    check(len(got) == n, f'letter {L}: {len(got)} != {n}')
    check(all((k[:1].upper() if k[:1].isalpha() and k[:1].isascii() else '#') == L for k in (sortkey(json.loads(g)['term']) for g in got)), f'letter {L} holds others')
    check(all(json.loads(g)['L'] == L for g in got), f'letter {L}: an entry carries another letter')

# ---- pages in notebook order, as the helper orders them
docs = {d['d']: d for d in head['docs']}
rank = {}
for i, (pid, doc, n) in enumerate(db.execute("SELECT p.pid, p.doc, coalesce(p.n,0) FROM pages p LEFT JOIN docs d ON d.doc=p.doc"
                                             " ORDER BY lower(coalesce(d.title,'')), p.doc, p.n, p.pid")):
    rank[pid] = i
docidx = {d['doc']: d['d'] for d in head['docs']}
pinfo = {pid: (docidx[doc], n or 0) for pid, doc, n in db.execute("SELECT pid, doc, n FROM pages")}

# ---- word entries: recompute their pages from the words table
alias = {n: norm(s) for n, s in db.execute("SELECT norm, suggest FROM errata")}
occ = defaultdict(lambda: defaultdict(list))         # term -> pid -> [misread?]
for pid, nm in db.execute("SELECT pid, norm FROM words ORDER BY pid, i"):
    t = alias.get(nm, nm); occ[t][pid].append(nm in alias)
nword = 0
for e in entries:
    if e['kind'] != 'word': continue
    nword += 1
    pages = occ.get(e['key'], {})
    want = sorted(pages, key=lambda p: rank[p])
    check(e['pages'] == len(want), f"{e['key']}: pages {e['pages']} != {len(want)}")
    exp = [{'d': pinfo[p][0], 'n': pinfo[p][1], 'u': int(all(pages[p]))} for p in want[:12]]
    got = [{'d': l['d'], 'n': l['n'], 'u': l.get('u', 0)} for l in e['loc']]
    check(got == exp, f"{e['key']}: locators differ")
    check(e.get('more', 0) == max(0, len(want) - 12), f"{e['key']}: more")

# ---- headings
hrows = defaultdict(set)
for pid, row, text in db.execute("SELECT pid, row, text FROM rows WHERE heading=1"):
    hrows[pid].add(re.sub(r'\s+', ' ', (text or '').strip(' .,:;-')).lower())
page_pid = {p: pid for pid, p in db.execute("SELECT pid, page FROM pages")}
for e in entries:
    if e['kind'] == 'heading':
        for l in e['loc']:
            check(e['term'].lower() in hrows[page_pid[l['page']]], f"heading {e['term']} not on its page")

# ---- concepts, see, see also
names = {e['term'] for e in entries}
opens = {('c:' + e['cid'] if e['kind'] == 'concept' else 'w:' + e['key']): e['term'] for e in entries if e['kind'] in ('concept', 'word')}
ccids = {e['cid'] for e in entries if e['kind'] == 'concept'}
hit = {c for (c,) in db.execute("SELECT DISTINCT cid FROM chits")}
check(hit <= ccids, f'concepts without an entry: {sorted(hit - ccids)[:5]}')
for e in entries:
    for s in e.get('see', []): check(s in names, f"see {s} is not an entry")
    for s in e.get('also', []): check(s in names, f"see also {s} is not an entry")
    check(e['term'] not in e.get('also', []), f"{e['term']} sees itself")
    # each see-also name opens the entry it names: "c:<cid>" that concept, "w:<key>" that word
    ak = e.get('ak', [])
    check(len(ak) == len(e.get('also', [])), f"{e['term']}: see-also targets do not match its names")
    for s, k in zip(e.get('also', []), ak):
        check(k in opens and opens[k] == s, f"{e['term']}: see also {s} opens {k}, which is {opens.get(k)}")

kinds = defaultdict(int)
for e in entries: kinds[e['kind']] += 1
print(f"register: {len(entries)} entries ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))}), "
      f"{sum(1 for e in entries if any(l.get('u') for l in e.get('loc', [])))} with a misread locator; {nword} word entries recomputed")
print('FAIL\n  ' + '\n  '.join(fails[:20]) if fails else 'all checks pass')

if '--print' in sys.argv:
    sig = {d: docs[d]['sig'] for d in docs}
    for e in entries:
        if e['kind'] == 'see': print(f"{e['term']}, see {'; '.join(e['see'])}"); continue
        loc = '; '.join(('*' if l.get('h') else '') + f"{sig[l['d']]} {l['n']}" + ('†' if l.get('u') else '') for l in e['loc'])
        print(f"{e['term']}, {loc}" + (f" (+{e['more']})" if e.get('more') else '') + (f"\n    see also {', '.join(e['also'])}" if e.get('also') else ''))
sys.exit(1 if fails else 0)
