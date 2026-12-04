"""Tide marks: build a copy of a library, add one stroke to one page (rmscene), build again, take it away.

    python3 tides_check.py <ocohelper binary> <xochitl dir>

Expects: a first mark on every inked page; after a new stroke, exactly one new mark on that page, counting one
stroke, dated by the file's mtime; after the stroke is erased, no new mark. Nothing is written outside a temp dir.
"""
import copy, glob, json, os, shutil, subprocess, sys, tempfile
from rmscene import read_blocks, write_blocks
from rmscene.scene_stream import SceneLineItemBlock
from rmscene.tagged_block_common import CrdtId

binary, src = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
tmp = tempfile.mkdtemp(); x = os.path.join(tmp, 'x'); shutil.copytree(src, x); d = os.path.join(tmp, 'd.db')
run = os.environ.get('RUNNER', '').split() + [binary]

def build():
    out = subprocess.run(run + ['build', os.path.join(x, 'rm-search-index.db'), x, d], capture_output=True, text=True, check=True).stdout
    return json.loads(out.strip().splitlines()[-1])
def q(*a):
    return [json.loads(l) for l in subprocess.run(run + ['q', d, 'tides', *a], capture_output=True, text=True, check=True).stdout.splitlines() if l]

ok = True
def check(name, cond, got):
    global ok; ok &= bool(cond); print(('PASS ' if cond else 'FAIL ') + name + ': ' + json.dumps(got))

first = build(); s = q()[0]
check('first build marks every inked page once', first['tides'] == s['pages'] == s['marks'] and s['later'] == 0 and s['pages'] > 0, [first['tides'], s])
again = build(); check('nothing changed, no marks', again['tides'] == 0 and again['redone'] == 0, again['tides'])

page = sorted(glob.glob(os.path.join(x, '*', '*.rm')))[0]; pid = os.path.basename(page)[:-3]
orig = open(page, 'rb').read()
with open(page, 'rb') as f: blocks = list(read_blocks(f))
lines = [b for b in blocks if isinstance(b, SceneLineItemBlock) and b.item.value is not None]
last = lines[-1]; top = max(b.item.item_id.part2 for b in lines)
nb = copy.deepcopy(last); nb.item.item_id = CrdtId(last.item.item_id.part1, top + 7)
nb.item.left_id = last.item.item_id; nb.item.right_id = CrdtId(0, 0)
blocks.insert(blocks.index(last) + 1, nb)
with open(page, 'wb') as f: write_blocks(f, blocks)
T = 1798761600   # 2027-01-01, so the mark's date is the file's, not the clock's
os.utime(page, (T, T))
r = build(); marks = q(pid)
check('a new stroke makes one new mark on its page', r['tides'] == 1 and marks[0]['marks'] == 2, [r['tides'], marks[0]])
check('the mark counts one stroke, at the file time', marks[-1] == {'upto': top + 7, 'at': T, 'n': 1}, marks[-1])
s = q()[0]; check('one mark now dates a band at both ends', s['later'] == 1 and s['last'] == T, s)

open(page, 'wb').write(orig); os.utime(page, (T + 60, T + 60))
r = build(); check('erasing it makes no mark', r['tides'] == 0 and r['redone'] == 1 and q(pid)[0]['marks'] == 2, [r['tides'], r['redone']])

os.remove(os.path.join(tmp, 'yours.db')); r = build()
check('marks live in yours.db, not the index (a lost yours.db starts over)', r['tides'] == 0 and q()[0]['marks'] == 0, [r['tides'], q()[0]])
os.remove(d); r = build(); check('a rebuilt index marks afresh into a new yours.db', r['tides'] == s['pages'], r['tides'])
shutil.rmtree(tmp)
print('all checks pass' if ok else 'FAILED'); sys.exit(0 if ok else 1)
