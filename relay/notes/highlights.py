"""Print the text you highlighted on reMarkable pages, as JSON {page_id: "text"}.
Usage: python3 highlights.py PAGE_ID=FILE.rm [...]
Reads .rm v6 files with rmscene (MIT). Pages it can't read are skipped."""
import json
import sys

try:
    from rmscene import read_blocks
    from rmscene.scene_stream import SceneGlyphItemBlock
except Exception as e:  # rmscene missing: report nothing, the caller logs it
    print(json.dumps({"_error": f"rmscene unavailable: {e}"}))
    sys.exit(0)

out = {}
for arg in sys.argv[1:]:
    page_id, _, path = arg.partition("=")
    texts = []
    try:
        with open(path, "rb") as f:
            for block in read_blocks(f):
                if isinstance(block, SceneGlyphItemBlock):
                    v = getattr(block.item, "value", None)
                    t = getattr(v, "text", "") if v is not None else ""
                    if t and t.strip():
                        texts.append(" ".join(t.split()))
    except Exception:
        continue
    if texts:
        # one passage per line, duplicates (re-highlights) dropped, order kept
        seen = set()
        uniq = [t for t in texts if not (t in seen or seen.add(t))]
        out[page_id] = "\n".join(uniq)
print(json.dumps(out, ensure_ascii=False))
