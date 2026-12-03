"""Lay out the synthetic library the way the tablet does, for the desktop runner:
<dir>/rm-search-index.db, <dir>/<doc>.metadata, <dir>/<doc>.content, <dir>/<doc>/<page>.rm

    python3 make_xochitl.py <lab out dir> <xochitl dir>
(<lab out dir> comes from lab/synth_corpus.py and lab/synth_rm.py.) Synthetic data only.
"""
import datetime, json, os, shutil, sys
src, dst = sys.argv[1], sys.argv[2]
shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst)
shutil.copy(os.path.join(src, 'rm-search-index.db'), dst)
corpus = json.load(open(os.path.join(src, 'corpus.json')))
pages = {}
for p in corpus['pages']: pages.setdefault(p['doc'] if 'doc' in p else p['notebook'], []).append(p)
for nb in corpus['notebooks']:
    ps = sorted(pages.get(nb['id'], []), key=lambda p: p['index'])
    last = max((p['date'] for p in ps), default='2026-01-01')
    ms = int(datetime.datetime.fromisoformat(last).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)
    json.dump({"visibleName": nb['title'], "type": "DocumentType", "lastModified": str(ms), "parent": ""},
              open(os.path.join(dst, nb['id'] + '.metadata'), 'w'), indent=4)
    ms_of = lambda d: str(int(datetime.datetime.fromisoformat(d).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000))
    json.dump({"cPages": {"pages": [{"id": p['id'], "idx": {"timestamp": "1:2", "value": f"b{i}"}, "modifed": ms_of(p['date']), "template": {"timestamp": "1:1", "value": "Blank"}}
                                    for i, p in enumerate(ps)]}, "formatVersion": 2, "fileType": "notebook"},
              open(os.path.join(dst, nb['id'] + '.content'), 'w'), indent=4)
    rmdir = os.path.join(src, 'rm', nb['id'])
    if os.path.isdir(rmdir): shutil.copytree(rmdir, os.path.join(dst, nb['id']))
print(json.dumps({"notebooks": len(corpus['notebooks']), "pages": len(corpus['pages'])}))
