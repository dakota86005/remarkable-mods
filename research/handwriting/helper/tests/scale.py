"""Scale test: clone a (synthetic) library N times under new page ids, with hard links to the .rm files,
then time a full build, a no-change rebuild, a one-page change, and queries.

    python3 scale.py <ocohelper> <native.db> <rm root> <work dir> <copies>
Set OCO_LEXICON to time concept tagging and the related/concept verbs too.
"""
import json, os, shutil, sqlite3, subprocess, sys, time, uuid
exe, native, root, work, n = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
db = os.path.join(work, 'native.db'); shutil.copy(native, db); rm = os.path.join(work, 'rm')
c = sqlite3.connect(db); rows = c.execute("select entryId, pageId, handwrittenText, wordStrokes from search where type=1").fetchall()
for k in range(1, n):
    for doc, pid, text, ws in rows:
        nd, np_ = f"{doc[:-4]}{k:04d}", str(uuid.uuid4())
        os.makedirs(os.path.join(rm, nd), exist_ok=True)
        os.link(os.path.join(root, doc, pid + '.rm'), os.path.join(rm, nd, np_ + '.rm'))
        c.execute("insert into search(entryId, pageId, handwrittenText, wordStrokes, type) values(?,?,?,?,1)", (nd, np_, text, ws))
for doc, pid, *_ in rows:
    os.makedirs(os.path.join(rm, doc), exist_ok=True); os.link(os.path.join(root, doc, pid + '.rm'), os.path.join(rm, doc, pid + '.rm'))
c.commit()
total = c.execute("select count(*) from search where type=1").fetchone()[0]; c.close()
out = os.path.join(work, 'oco.db')
def run(*a):
    t = time.perf_counter(); r = subprocess.run([exe, *a], capture_output=True, text=True); return r, (time.perf_counter() - t) * 1000
res = {"pages": total}
r, ms = run('build', db, rm, out); res['full_build'] = json.loads(r.stdout); res['full_build_wall_ms'] = round(ms)
r, ms = run('build', db, rm, out); res['nochange_build_ms'] = json.loads(r.stdout)['ms']
c = sqlite3.connect(db); c.execute("update search set handwrittenText = handwrittenText || ' extra' where rowid = (select min(rowid) from search)"); c.commit(); c.close()
r, ms = run('build', db, rm, out); b = json.loads(r.stdout); res['one_page_change'] = {"redone": b['redone'], "ms": b['ms']}
c = sqlite3.connect(out); some = c.execute("select page from pages p join chits using(pid) group by pid order by count(*) desc limit 1").fetchone(); c.close()
verbs = [['concordance', 'rest'], ['concordance', 'attentoin', 'fuzzy'], ['search', 'water', 'rain'], ['status']]
if some: verbs += [['related', some[0]], ['concept', 'insulin']]       # with OCO_LEXICON set
for verb in verbs:
    times = []
    for _ in range(7):
        r, _ = run('q', out, *verb); times.append(json.loads(r.stderr.strip().splitlines()[-1])['ms'])
    res[' '.join(verb[:1] if verb[0] == 'related' else verb)] = {"hits": r.stdout.count('\n'), "median_ms": sorted(times)[3]}
res['derived_db_mb'] = round(os.path.getsize(out) / 1e6, 1)
print(json.dumps(res, indent=1))
