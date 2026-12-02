"""Writes daybook-ink.rm: a v6 page (paper 1620 x 2160) with two strokes, made
with rmscene's writer, for the Daybook archive tests.
    python3 make-rm.py <wheels dir> <out.rm>"""
import glob, os, sys
for whl in glob.glob(os.path.join(sys.argv[1], "*.whl")):
    sys.path.insert(0, whl)
from uuid import UUID
from rmscene import scene_stream as ss, scene_items as si
from rmscene.crdt_sequence import CrdtSequenceItem
from rmscene.tagged_block_common import CrdtId, LwwValue

layer = CrdtId(0, 11)
def line(i, tool, color, pts, rgba=None):
    ln = si.Line(color, tool, [si.Point(x, y, 0, 0, w * 4, 200) for x, y, w in pts], 2.0, 0.0, None, rgba)
    return ss.SceneLineItemBlock(parent_id=layer, item=CrdtSequenceItem(CrdtId(1, 100 + i), CrdtId(0, 0), CrdtId(0, 0), 0, ln))
blocks = [
    ss.AuthorIdsBlock(author_uuids={1: UUID(int=1)}),
    ss.MigrationInfoBlock(migration_id=CrdtId(1, 1), is_device=True),
    ss.PageInfoBlock(loads_count=1, merges_count=0, text_chars_count=0, text_lines_count=0),
    ss.SceneInfo(current_layer=LwwValue(CrdtId(0, 0), layer), background_visible=LwwValue(CrdtId(0, 0), True), root_document_visible=LwwValue(CrdtId(0, 0), True), paper_size=(1620, 2160)),
    ss.SceneTreeBlock(tree_id=layer, node_id=CrdtId(0, 0), is_update=True, parent_id=CrdtId(0, 1)),
    ss.TreeNodeBlock(si.Group(node_id=layer, label=LwwValue(CrdtId(0, 12), "Layer 1"), visible=LwwValue(CrdtId(0, 0), True))),
    ss.SceneGroupItemBlock(parent_id=CrdtId(0, 1), item=CrdtSequenceItem(CrdtId(0, 13), CrdtId(0, 0), CrdtId(0, 0), 0, layer)),
    line(1, si.Pen.FINELINER_2, si.PenColor.BLACK, [(-810, 0, 3), (0, 1080, 3), (810, 2160, 3)]),
    line(2, si.Pen.HIGHLIGHTER_2, si.PenColor.HIGHLIGHT, [(-100, 500, 30), (100, 500, 30)], (255, 237, 117, 255)),
    line(3, si.Pen.ERASER, si.PenColor.BLACK, [(0, 0, 10), (5, 5, 10)]),
]
with open(sys.argv[2], "wb") as f:
    ss.write_blocks(f, blocks, options={"version": "3.29"})
