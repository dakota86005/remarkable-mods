"""Check the helper's concept tagging and related pages against a Python re-implementation, then grade
its links on the synthetic linking eval set (../../linking: 141 notes, 8% simulated recognition noise).

    python3 compare_links.py <ocohelper binary> <work dir> [noise]

Builds a text-only native index from the eval notes (linking reads only the words, so no ink is
needed), runs `build` with the lexicon and the everyday-English list ($OCO_COMMON, else
../tools/common-en.txt when present; see tools/make_common_en.py), then `related` for every note.
Prints counts and precision only. Synthetic data only.
"""
import json, math, os, sqlite3, subprocess, sys, uuid
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'linking', 'scripts'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'lab'))
from common import Lexicon, STOP, load_eval, toks          # noqa: E402
import ocotillo_index as oi                                 # noqa: E402

binary, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
noise = float(sys.argv[3]) if len(sys.argv) > 3 else 0.08
LEX = os.path.join(HERE, '..', '..', 'linking', 'data', 'lexicon.txt')
COMMON = os.environ.get('OCO_COMMON') or os.path.join(HERE, '..', 'tools', 'common-en.txt')
ZIPF = {}                                                   # folded word -> Zipf x 100, as register.c reads it
if os.path.exists(COMMON):
    for line in open(COMMON, encoding='utf-8'):
        if line.startswith('#') or '\t' not in line: continue
        w, z = line.rstrip('\n').split('\t', 1); w = oi.norm(w)
        if w: ZIPF[w] = max(ZIPF.get(w, -1), int(float(z) * 100 + .5))
else: COMMON = ''
print(f"everyday English: {len(ZIPF)} words" if ZIPF else "everyday English: none (no common-en.txt): every word may explain a link")
os.makedirs(work, exist_ok=True)
notes, grade, ltype, ff = load_eval(noise)
N = len(notes)
ns = uuid.UUID('8a7f6c1e-0c0a-4f7e-9a51-6f6c6b9d2a10')
pid = [str(uuid.uuid5(ns, n['id'])) for n in notes]
doc = {nb: str(uuid.uuid5(ns, 'nb:' + nb)) for nb in sorted({n['notebook'] for n in notes})}

# ---- a native index and a xochitl directory with titles and page order
root = os.path.join(work, 'xochitl'); os.makedirs(root, exist_ok=True)
native = os.path.join(work, 'native.db')
if os.path.exists(native): os.remove(native)
con = sqlite3.connect(native)
con.execute('CREATE TABLE search(entryId TEXT, pageId TEXT, type INT, handwrittenText TEXT, wordStrokes TEXT)')
con.execute('CREATE TABLE generation(value INT)'); con.execute('INSERT INTO generation VALUES(1)')
for i, n in enumerate(notes):
    con.execute('INSERT INTO search VALUES(?,?,1,?,?)', (doc[n['notebook']], pid[i], n['text'], ''))
con.commit(); con.close()
for nb, d in doc.items():
    ps = sorted((n['date'], i) for i, n in enumerate(notes) if n['notebook'] == nb)
    json.dump({"visibleName": nb, "type": "DocumentType", "lastModified": "1796169600000", "parent": ""}, open(os.path.join(root, d + '.metadata'), 'w'))
    json.dump({"cPages": {"pages": [{"id": pid[i]} for _, i in ps]}, "formatVersion": 2}, open(os.path.join(root, d + '.content'), 'w'))
def build(fuzzy):
    derived = os.path.join(work, f'derived_f{fuzzy}.db')
    for f in (derived, derived + '-wal', derived + '-shm'):
        if os.path.exists(f): os.remove(f)
    b = subprocess.run([binary, 'build', native, root, derived], env=dict(os.environ, OCO_LEXICON=LEX, OCO_FUZZY=str(fuzzy), OCO_COMMON=COMMON),
                       capture_output=True, text=True, check=True)
    print(f'build (OCO_FUZZY={fuzzy})', json.loads(b.stdout)['links'])
    return derived
derived = build(0)       # the Python reference below has no errata step, so compare without it

# ---- Python reference: the same rules as links.c
lex = Lexicon(LEX)
QUIET = oi.LINK_STOP | oi.GENERIC
junk = oi.junk_token
tok = [toks(n['text']) for n in notes]
content = [[t for t in tk if t not in STOP and not t.isdigit()] for tk in tok]
got = [lex.concepts(tk)[0] for tk in tok]
par = [lex.concepts(tk)[1] for tk in tok]
terms = [Counter(c) + Counter({'C:' + k: v for k, v in g.items()}) + Counter({'P:' + k: 1 for k in p}) for c, g, p in zip(content, got, par)]
df = Counter(t for tm in terms for t in tm)
idf = {t: math.log((1 + N) / (1 + d)) + 1 for t, d in df.items()}
vec = []
for tm in terms:
    v = {t: (1 + math.log(c)) * idf[t] for t, c in tm.items()}
    nr = math.sqrt(sum(x * x for x in v.values())) or 1
    vec.append({t: x / nr for t, x in v.items()})
ncontent = [len({t for t in c if t not in QUIET and not junk(t)}) for c in content]
rare_df = max(2, 0.03 * N)
EVERYDAY = 450                                              # Zipf 4.5: links.c EVERYDAY
def rare(t): return not t.startswith(('C:', 'P:')) and len(t) >= 3 and t not in QUIET and not junk(t) and df[t] <= rare_df and ZIPF.get(t, -1) < EVERYDAY
def solo(t): return rare(t) and df[t] <= 2 and len(t) >= 4  # written on these two pages only
def cos(i, j): return sum(x * vec[j].get(t, 0) for t, x in vec[i].items())
def explained(i, j):
    shared = [t for t in terms[i] if t in terms[j]]
    return bool(set(got[i]) & set(got[j])) or sum(1 for t in shared if rare(t)) >= 2 or any(solo(t) for t in shared)
def ranked(i, same_penalty=True, need_why=True):
    if ncontent[i] < 3: return []
    out = []
    for j in range(N):
        if j == i or ncontent[j] < 3: continue
        c = cos(i, j)
        if c <= 0 or (need_why and not explained(i, j)): continue
        out.append((c * (0.6 if same_penalty and notes[i]['notebook'] == notes[j]['notebook'] else 1), j))
    return sorted(out, reverse=True)

# ---- 1. concept hits per page
d = sqlite3.connect(derived)
cpid = {p: k for k, p in enumerate(pid)}
chits = [Counter() for _ in notes]
for page, cid in d.execute('SELECT p.page, c.cid FROM chits c JOIN pages p USING(pid)'):
    chits[cpid[page]][cid] += 1
same = sum(chits[i] == got[i] for i in range(N))
print(f'concept hits: {same}/{N} pages match Python exactly ({sum(sum(g.values()) for g in got)} hits)')

# ---- 2. related: C top-3 vs Python top-3
agree, maxd, c_top1 = 0, 0.0, []
for i in range(N):
    r = subprocess.run([binary, 'q', derived, 'related', pid[i], '3'], capture_output=True, text=True)
    c = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    p = ranked(i)[:3]
    ok = [cpid[x['page']] for x in c] == [j for _, j in p]
    if ok: maxd = max([maxd] + [abs(x['score'] - s) for x, (s, _) in zip(c, p)])
    agree += ok
    c_top1.append((c[0]['score'], cpid[c[0]['page']], c[0]['why'], c[0]['slip']) if c else None)
print(f'related top-3: {agree}/{N} notes identical to Python (largest score difference {maxd:.5f})')

# ---- 3. grade the slips (top-1 per page, only when explained)
queries = [i for i in range(N) if grade[i].sum() > 0]
ffs = {frozenset(x) for x in ff}
def report(name, top1):
    shown = [(s, i, j) for i, t in enumerate(top1) if t for s, j in [t[:2]]]
    shown.sort(reverse=True)
    good = [grade[i, j] > 0 for _, i, j in shown]
    fr = sum(frozenset((i, j)) in ffs for _, i, j in shown)
    line = f'{name:34} pages with a slip {len(shown):3}/{N}  precision {sum(good) / max(1, len(good)):.2f}  false friends shown {fr}'
    # the highest threshold-free cut that keeps precision >= 0.95 / 0.90
    for target in (0.95, 0.90):
        best = 0
        for k in range(1, len(good) + 1):
            if sum(good[:k]) / k >= target: best = k
        line += f'  | at {target:.2f}: {best} slips (score >= {shown[best - 1][0]:.3f})' if best else f'  | at {target:.2f}: none'
    print(line)
report('helper (C), no errata (OCO_FUZZY=0)', c_top1)
sl = [t for t in c_top1 if t and t[3]]
print(f'shown as cf. slips (slip=true): {len(sl)} pages, precision {sum(grade[i, t[1]] > 0 for i, t in enumerate(c_top1) if t and t[3]) / max(1, len(sl)):.2f}')
for fz in (1, 2):
    dz = build(fz); top = []
    for i in range(N):
        r = subprocess.run([binary, 'q', dz, 'related', pid[i], '1'], capture_output=True, text=True)
        c = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
        top.append((c[0]['score'], cpid[c[0]['page']], c[0]['why']) if c else None)
    report(f'helper (C), OCO_FUZZY={fz}', top)
    er = subprocess.run([binary, 'q', dz, 'errata'], capture_output=True, text=True).stdout.splitlines()
    ok = 0
    clean = {w.lower() for n in notes for w in toks(n['clean'])}
    for l in er:
        e = json.loads(l); ok += e['suggest'] in clean
    if fz == 1: print(f'errata: {len(er)} places; suggestion is a word of the clean notes in {ok}')
for nm, pen, why in (('Python, no same-notebook penalty', False, True), ('Python, no explanation filter', True, False)):
    report(nm, [(r[0][0], r[0][1]) if r else None for r in (ranked(i, pen, why) for i in range(N))])
# P@1 over the eval queries with the unfiltered ranking, to set beside 09's table (which adds a fuzzy step)
p1 = [grade[i, ranked(i, False, False)[0][1]] > 0 if ranked(i, False, False) else False for i in queries]
print(f'P@1 over {len(queries)} queries, unfiltered, no fuzzy step: {sum(p1) / len(queries):.2f}')
print('why:', Counter(t[2] for t in c_top1 if t))
