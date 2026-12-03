"""Daybook: read reMarkable v6 page files (.rm) and print their strokes as JSON.

    python3 rm2json.py <wheels dir> page1.rm [page2.rm ...]

Prints one JSON object: {"pages": [{"paper": [w, h] | null, "lines": [...]}, ...]}
in the order given. Each line: {"tool": int, "color": int, "rgba": [r,g,b,a] | null,
"pts": [x, y, width, pressure, x, y, ...]} in the tablet's own units (x measured
from the middle of the page, y from the top; width already divided by 4).

rmscene (MIT, github.com/ricklupton/rmscene) and its one dependency are loaded
straight from their wheel files, so the server needs no pip or virtualenv.
"""
import glob
import json
import os
import sys

wheels = sys.argv[1]
for whl in sorted(glob.glob(os.path.join(wheels, "*.whl"))):
    sys.path.insert(0, whl)

import logging

logging.disable(logging.WARNING)  # rmscene logs every unknown block

from rmscene import read_tree  # noqa: E402
from rmscene import scene_items as si  # noqa: E402

SKIP = {si.Pen.ERASER, si.Pen.ERASER_AREA}


def page(path):
    with open(path, "rb") as f:
        tree = read_tree(f)
    info = tree.scene_info
    paper = list(info.paper_size) if info is not None and info.paper_size else None
    lines = []
    for item in tree.walk():
        if not isinstance(item, si.Line) or item.tool in SKIP or not item.points:
            continue
        pts = []
        for p in item.points:
            pts += [round(p.x, 2), round(p.y, 2), round(p.width / 4, 2), p.pressure]
        rgba = list(item.color_rgba) if getattr(item, "color_rgba", None) else None
        lines.append({"tool": int(item.tool), "color": int(item.color), "rgba": rgba, "pts": pts})
    return {"paper": paper, "lines": lines}


out = []
for path in sys.argv[2:]:
    try:
        out.append(page(path))
    except Exception as err:  # one unreadable page shouldn't sink the year
        out.append({"paper": None, "lines": [], "error": f"{type(err).__name__}: {err}"})
json.dump({"pages": out}, sys.stdout, separators=(",", ":"))
