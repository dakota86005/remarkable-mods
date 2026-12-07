"""Convert a Supernote .note into a reMarkable notebook (.rmdoc) with native
v6 strokes. Nomad ink lives on a layer named "Nomad"; an empty layer "Mine"
is current, so ink added on the reMarkable stays separate from Nomad updates."""
import io, json, sys, time, uuid, zipfile
from uuid import UUID
import supernotelib as sn
from rmscene import write_blocks
from rmscene import scene_items as si
from rmscene.crdt_sequence import CrdtSequence, CrdtSequenceItem
from rmscene.scene_stream import (AuthorIdsBlock, MigrationInfoBlock, PageInfoBlock, SceneInfo,
                                  SceneTreeBlock, TreeNodeBlock, SceneGroupItemBlock, SceneLineItemBlock)
from rmscene.tagged_block_common import CrdtId, LwwValue
from sntp import parse_totalpath, apply_erasers

PAPER = (1620, 2160)          # Paper Pro page, x centred
NOMAD_LAYER, MINE_LAYER = CrdtId(0, 11), CrdtId(0, 14)
PX_W = 6.0                    # Nomad thickness 500 ~ 6 px on its 1404-wide page


def page_blocks(strokes, src_w=1404, src_h=1872):
    k = PAPER[0] / src_w
    L = lambda v, t=1: LwwValue(timestamp=CrdtId(0, t), value=v)
    yield AuthorIdsBlock(author_uuids={1: UUID("6e6f6d61-642d-4f63-6f74-696c6c6f0001")})
    yield MigrationInfoBlock(migration_id=CrdtId(1, 1), is_device=True)
    yield PageInfoBlock(loads_count=1, merges_count=0, text_chars_count=0, text_lines_count=0)
    yield SceneInfo(current_layer=L(MINE_LAYER), background_visible=L(True),
                    root_document_visible=L(True), paper_size=PAPER)
    for lid, label, left, item in ((NOMAD_LAYER, "Nomad", CrdtId(0, 0), CrdtId(0, 13)),
                                   (MINE_LAYER, "Mine", CrdtId(0, 13), CrdtId(0, 16))):
        yield SceneTreeBlock(tree_id=lid, node_id=CrdtId(0, 0), is_update=True, parent_id=CrdtId(0, 1))
        yield TreeNodeBlock(si.Group(node_id=lid, label=LwwValue(timestamp=CrdtId(0, lid.part2 + 1), value=label),
                                     visible=L(True, 0)))
        yield SceneGroupItemBlock(parent_id=CrdtId(0, 1), item=CrdtSequenceItem(
            item_id=item, left_id=left, right_id=CrdtId(0, 0), deleted_length=0, value=lid))
    prev = CrdtId(0, 0)
    for n, s in enumerate(strokes):
        base = s.thickness / 500 * PX_W * k
        pts = []
        for (x, y), p in zip(s.points, s.pressure):
            pr = min(p, 2048) / 2048  # Nomad writing pressure sits ~400-2000 of 4096
            w = base * (0.7 + 0.5 * pr)
            pts.append(si.Point(x=x * k - PAPER[0] / 2, y=y * k, speed=0, direction=0,
                                width=max(1, round(w * 4)), pressure=round(pr * 255)))
        cid = CrdtId(1, 100 + n)
        yield SceneLineItemBlock(parent_id=NOMAD_LAYER, item=CrdtSequenceItem(
            item_id=cid, left_id=prev, right_id=CrdtId(0, 0), deleted_length=0,
            value=si.Line(color=si.PenColor.BLACK, tool=si.Pen.BALLPOINT_2, points=pts,
                          thickness_scale=2.0, starting_length=0.0)))
        prev = cid


def page_bytes(strokes):
    buf = io.BytesIO()
    write_blocks(buf, list(page_blocks(strokes)), options={"version": "3.1"})
    return buf.getvalue()


def convert(note_path, name=None):
    nb = sn.load_notebook(note_path)
    doc = str(uuid.uuid4()); now = str(int(time.time() * 1000))
    pages, texts = [], []
    for i in range(nb.get_total_pages()):
        pg = nb.get_page(i)
        tp = pg.get_totalpath()
        strokes = apply_erasers(parse_totalpath(tp, nb.get_width(), nb.get_height()), 9.0) if tp else []
        pid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"nomad:{nb.get_metadata().header.get('FILE_ID')}:{pg.metadata.get('PAGEID')}"))
        pages.append((pid, page_bytes(strokes)))
    content = {"fileType": "notebook", "formatVersion": 2, "orientation": "portrait", "pageCount": len(pages),
               "cPages": {"pages": [{"id": pid, "idx": {"timestamp": "1:2", "value": chr(ord('a') + i) if i < 26 else f"z{i}"},
                                     "template": {"timestamp": "1:1", "value": "Blank"}} for i, (pid, _) in enumerate(pages)],
                          "original": {"timestamp": "0:0", "value": -1}, "lastOpened": {"timestamp": "1:1", "value": pages[0][0]},
                          "uuids": [{"first": "6e6f6d61-642d-4f63-6f74-696c6c6f0001", "second": 1}]},
               "customZoomCenterX": 0, "customZoomCenterY": 1080, "customZoomOrientation": "portrait",
               "customZoomPageHeight": 2160, "customZoomPageWidth": 1620, "customZoomScale": 1, "zoomMode": "bestFit"}
    meta = {"visibleName": name or note_path.rsplit('/', 1)[-1].rsplit('.', 1)[0], "type": "DocumentType", "parent": "",
            "createdTime": now, "lastModified": now, "lastOpened": "0", "lastOpenedPage": 0, "pinned": False}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{doc}.content", json.dumps(content))
        z.writestr(f"{doc}.metadata", json.dumps(meta))
        for pid, b in pages:
            z.writestr(f"{doc}/{pid}.rm", b)
    return out.getvalue()


def page_strokes(note_path):
    nb = sn.load_notebook(note_path)
    out = []
    for i in range(nb.get_total_pages()):
        pg = nb.get_page(i)
        tp = pg.get_totalpath()
        st = apply_erasers(parse_totalpath(tp, nb.get_width(), nb.get_height()), 9.0) if tp else []
        pid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"nomad:{nb.get_metadata().header.get('FILE_ID')}:{pg.metadata.get('PAGEID')}"))
        out.append((pid, st))
    return out


if __name__ == "__main__":
    data = convert(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
    open(sys.argv[2], "wb").write(data)
    print(sys.argv[2], len(data))
