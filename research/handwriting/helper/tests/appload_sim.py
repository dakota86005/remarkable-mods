"""Play AppLoad's side of the backend socket against ocohelper, the way the Mods app's bridge is driven:
a SOCK_SEQPACKET socket, each message a {int type; int length;} packet followed by the payload packet.

    python3 appload_sim.py <ocohelper binary> <xochitl dir> <state dir>

<xochitl dir> holds rm-search-index.db and <doc>/<page>.rm, like the tablet. Set OCO_LEXICON (the concept checks need it). Starts the helper as
backend/entry (set RUNNER=qemu-aarch64 to run the tablet build under emulation), sends requests, checks replies, then sends TERMINATE. Prints timings and counts only.
"""
import json, os, socket, struct, subprocess, sys, tempfile, time

binary, xochitl, state = map(os.path.abspath, sys.argv[1:4])
tmp = tempfile.mkdtemp(); sock_path = os.path.join(tmp, 'appload.sock')
entry = os.path.join(tmp, 'entry')                                       # AppLoad runs backend/entry <socket>
if os.environ.get('RUNNER'):     # e.g. RUNNER=qemu-aarch64 for the tablet build
    open(entry, 'w').write(f'#!/bin/sh\nexec {os.environ["RUNNER"]} {binary} serve "$1"\n'); os.chmod(entry, 0o755)
else:
    os.symlink(binary, entry)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); srv.bind(sock_path); srv.listen(1)
env = dict(os.environ, OCO_XOCHITL=xochitl, OCO_STATE=state)
proc = subprocess.Popen([entry, sock_path], env=env, stderr=subprocess.PIPE, text=True)
conn, _ = srv.accept(); conn.settimeout(20)

def send(type_, payload):
    b = payload.encode(); conn.send(struct.pack('ii', type_, len(b))); conn.send(b)

def request(rid, *args):
    t0 = time.perf_counter(); send(1, '\n'.join((rid,) + args)); out = []
    while True:
        t, n = struct.unpack('ii', conn.recv(8)); body = conn.recv(n).decode() if n else ''
        mid, _, data = body.partition('\n'); assert mid == rid, (mid, rid)
        if t == 2: out.append(json.loads(data))
        elif t == 3: return int(data), out, (time.perf_counter() - t0) * 1000

results = {}
rc, out, ms = request('a1', 'status');                 results['status'] = (rc, out[0]['pages'], round(ms, 2))
assert rc == 0 and out[0]['pages'] > 0, out
rc, out, ms = request('a2', 'concordance', 'rest');    results['concordance'] = (rc, len(out), round(ms, 2))
assert rc == 0 and out and all('bbox' in h and 'line_bbox' in h for h in out)
rc, out, ms = request('a3', 'concordance', 'attentoin', 'fuzzy'); results['concordance_fuzzy'] = (rc, len(out), round(ms, 2))
assert rc == 0 and out and all(h['distance'] > 0 for h in out)
rc, out, ms = request('a4', 'search', 'water', 'rain'); results['search'] = (rc, len(out), round(ms, 2))
assert rc == 0 and out
page = out[0]['page']
rc, out, ms = request('a5', 'page', page);             results['page'] = (rc, len(out) - 1, out[0]['status'], round(ms, 2))
assert rc == 0 and out[0]['status'] == 'ok'
rc, out, ms = request('a9', 'contents');               results['contents'] = (rc, len(out), round(ms, 2))
assert rc == 0 and out and all(h['text'] for h in out)
rc, out, ms = request('a10', 'loose_ends');            results['loose_ends'] = (rc, len(out), round(ms, 2))
assert rc == 0 and out and not any(h['done'] for h in out)
first = out[0]
rc, out, ms = request('a11', 'strip', first['page'], str(first['line']))
results['strip'] = (rc, len(out) - 1, sum(len(x['pts']) // 2 for x in out[1:]), round(ms, 2))
assert rc == 0 and out[0]['strokes'] == len(out) - 1 > 0
rc, out, ms = request('a12', 'concept', 'ketones');     results['concept'] = (rc, out[0].get('name') if out else None, len(out) - 1, round(ms, 2))
assert rc == 0 and out[0]['concept'] and len(out) > 1 and all(h['boxes'] for h in out[1:]), 'concept needs OCO_LEXICON'
rc, out, ms = request('a13', 'related', page);          results['related'] = (rc, len(out), round(ms, 2))
if out:   # "not related": the mark lands in <state>/yours.db and the pair is no longer offered; relink undoes it
    other = out[0]['page']
    rc1, o1, _ = request('a13u', 'unlink', page, other)
    _, o2, _ = request('a13r', 'related', page, '5')
    rc3, o3, _ = request('a13v', 'relink', page, other)
    _, o4, _ = request('a13s', 'related', page, '5')
    results['unlink'] = [rc1, o1[0]['pairs'], any(h['page'] == other for h in o2), rc3, o3[0]['pairs'], any(h['page'] == other for h in o4),
                         os.path.exists(os.path.join(state, 'yours.db'))]
    assert results['unlink'] == [0, 1, False, 0, 0, True, True], results['unlink']
assert rc == 0 and all(h['why'] in ('concept', 'words') for h in out)
rc, out, ms = request('a13l', 'links');                 results['links'] = (rc, out[0]['pages'], out[0]['linked'], out[0]['slips'], round(ms, 2))
assert rc == 0 and out[0]['linked'] == sum(out[0]['best_score_bins']) and out[0]['slips'] <= out[0]['linked']
rc, out, ms = request('a14', 'concept', 'zzzz');        assert rc == 3
rc, out, ms = request('a15', 'errata');                 results['errata'] = (rc, len(out), round(ms, 2))
assert rc == 0 and all(h['suggest'] and h['read'] for h in out)
rc, out, ms = request('a16', 'unread');                 results['unread'] = (rc, len(out), round(ms, 2))
assert rc == 0
rc, out, ms = request('a17', 'register');               head = out[0] if out else {}
assert rc == 0 and head['entries'] == sum(head['letters'].values()) and head['docs']
L = next(iter(head['letters']))
rc, out, ms = request('a18', 'register', L);           results['register'] = (rc, head['entries'], L, len(out), round(ms, 2))
assert rc == 0 and len(out) == head['letters'][L] and all(e['term'] and e['kind'] for e in out)
rc, out, ms = request('a19', 'catalog');                results['catalog'] = (rc, len(out), sum(len(c.get('subjects', [])) for c in out), round(ms, 2))
assert rc == 0 and [c['d'] for c in out if c['d'] >= 0] == [d['d'] for d in head['docs']] and all(c['title'] for c in out)
rc, out, ms = request('a20', 'heads');                  results['heads'] = (rc, out[0]['heads'] if out else None, round(ms, 2))
assert rc == 0 and out[0]['heads'] == len(out) - 1 and all(h['days'] >= 3 and len(h['when']) == h['days'] and h['last'] - h['first'] >= 14 * 86400000
                                                           and h['ref'][:2] in ('w:', 'c:') for h in out[1:])
assert [h['days'] for h in out[1:]] == sorted((h['days'] for h in out[1:]), reverse=True)
rc, out, ms = request('a21', 'echoes', '20790', '3');      results['echoes'] = (rc, out[0]['echoes'] if out else None, round(ms, 2))
assert rc == 0 and out[0]['echoes'] == len(out) - 1 and all(e['years'] >= 1 and e['page'] and 't' in e for e in out[1:])
rc, out, ms = request('a22', 'almanac');                 results['almanac'] = (rc, out[0]['year'] if out else None, out[0]['pages'] if out else None, round(ms, 2))
assert rc == 0 and len(out) == 13 and [m['m'] for m in out[1:]] == list(range(1, 13)) and sum(m['pages'] for m in out[1:]) == out[0]['pages']
assert all(len(m['subjects']) <= 4 and all(x['r'][:2] in ('w:', 'c:') for x in m['subjects']) for m in out[1:])
rc, out, ms = request('a23', 'tides');                  results['tides'] = (rc, out[0].get('pages') if out else None, round(ms, 2))
assert rc == 0 and out[0]['kept'] and out[0]['pages'] == out[0]['marks'] == results['status'][1]   # first run: one mark per inked page
rc, out, ms = request('a6', 'page', 'no-such-page');   results['page_missing'] = (rc, len(out))
assert rc == 3
rc, out, ms = request('a7', 'nonsense');               results['bad_verb'] = rc
assert rc == 2
rc, out, ms = request('a8', 'refresh');                results['refresh'] = (rc, out[0].get('build', {}).get('redone'), round(ms, 2))
assert rc == 0 and out[0]['refresh']
send(-1, ''); proc.wait(timeout=5); results['exit'] = proc.returncode
print(json.dumps(results))
