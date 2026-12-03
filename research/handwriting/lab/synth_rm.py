"""Write the synthetic library's pages as real reMarkable v6 .rm files (via rmscene), so tools that read
.rm files (the C helper prototype) can be tested without touching real notes.
Usage: python3 synth_rm.py out        -> out/rm/<docId>/<pageId>.rm
Stroke CRDT ids are kept exactly as in corpus.json ("1:120" -> CrdtId(1, 120)), so wordStrokes in
out/rm-search-index.db resolve against these files the way they do on the tablet.
"""
import json, os, sys, uuid, io
from rmscene import scene_items as si
from rmscene.scene_stream import (write_blocks, AuthorIdsBlock, MigrationInfoBlock, PageInfoBlock,
                                  SceneTreeBlock, TreeNodeBlock, SceneGroupItemBlock, SceneLineItemBlock)
from rmscene.tagged_block_common import CrdtId, LwwValue
from rmscene.crdt_sequence import CrdtSequenceItem

def page_blocks(strokes):
    yield AuthorIdsBlock(author_uuids={1: uuid.UUID(int=1)})
    yield MigrationInfoBlock(migration_id=CrdtId(1, 1), is_device=True)
    yield PageInfoBlock(loads_count=1, merges_count=0, text_chars_count=0, text_lines_count=0)
    yield SceneTreeBlock(tree_id=CrdtId(0, 11), node_id=CrdtId(0, 0), is_update=True, parent_id=CrdtId(0, 1))
    yield TreeNodeBlock(si.Group(node_id=CrdtId(0, 1)))
    yield TreeNodeBlock(si.Group(node_id=CrdtId(0, 11), label=LwwValue(timestamp=CrdtId(0, 12), value="Layer 1")))
    yield SceneGroupItemBlock(parent_id=CrdtId(0, 1), item=CrdtSequenceItem(
        item_id=CrdtId(0, 13), left_id=CrdtId(0, 0), right_id=CrdtId(0, 0), deleted_length=0, value=CrdtId(0, 11)))
    keys = sorted(strokes, key=lambda k: tuple(map(int, k.split(':'))))
    prev = CrdtId(0, 0)
    for k in keys:
        a, c = map(int, k.split(':'))
        pts = [si.Point(x=float(x), y=float(y), speed=8, direction=0, width=8, pressure=200) for x, y in strokes[k]]
        line = si.Line(color=si.PenColor.BLACK, tool=si.Pen.BALLPOINT_2, points=pts, thickness_scale=2.0, starting_length=0.0)
        iid = CrdtId(a, c)
        yield SceneLineItemBlock(parent_id=CrdtId(0, 11), item=CrdtSequenceItem(
            item_id=iid, left_id=prev, right_id=CrdtId(0, 0), deleted_length=0, value=line))
        prev = iid

def main(out):
    corpus = json.load(open(os.path.join(out, 'corpus.json')))
    n = 0
    for p in corpus['pages']:
        d = os.path.join(out, 'rm', p['doc']); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, p['id'] + '.rm'), 'wb') as f:
            write_blocks(f, page_blocks(p['strokes']), options={"version": "3.29"})
        n += 1
    print(n, 'pages written to', os.path.join(out, 'rm'))

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'out')
