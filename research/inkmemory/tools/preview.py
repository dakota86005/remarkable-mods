"""Side-by-side picture of spliced (Forger-lite) words and real copybook words. Synthetic text only.
  python tools/preview.py data/forger.jsonl data/copybook.jsonl runs/forger_preview.png"""
import json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ink import line_frame
try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit('pip install pillow for previews')

spliced, real, out = sys.argv[1:4]
rng = random.Random(0)
cols = []
for path, label in ((real, 'yours'), (spliced, 'spliced')):
    rows = [json.loads(l) for l in open(path)]
    cols.append((label, rng.sample(rows, min(8, len(rows)))))
S = 60
img = Image.new('L', (1400, 80 + 8 * 2 * S), 255); d = ImageDraw.Draw(img)
for c, (label, rows) in enumerate(cols):
    for k, r in enumerate(rows):
        ox, oy = 20 + c * 700, 60 + k * 2 * S
        d.text((ox, oy - 45), f'{label}: {r["text"]}', fill=110)
        for s in line_frame(r):
            pts = [(ox + x * S, oy + y * S) for x, y, _ in s]
            if len(pts) > 1: d.line(pts, fill=0, width=2)
            elif pts: d.point(pts[0], fill=0)
img.save(out); print('preview ->', out)
