"""Synthetic handwriting: Hershey single-stroke glyphs + per-glyph wobble -> pen strokes.
Each word -> list of strokes (list of (x,y) points). Used only for mockups; no real ink."""
import math, random
from HersheyFonts import HersheyFonts
_F = {}
def font(name):
    if name not in _F:
        f = HersheyFonts(); f.load_default_font(name); f.normalize_rendering(100); _F[name] = f
    return _F[name]

def glyph_strokes(f, ch):
    segs = list(f.lines_for_text(ch))
    strokes = []
    for (x1, y1), (x2, y2) in segs:
        if strokes and abs(strokes[-1][-1][0]-x1) < 1e-6 and abs(strokes[-1][-1][1]-y1) < 1e-6:
            strokes[-1].append((x2, y2))
        else:
            strokes.append([(x1, y1), (x2, y2)])
    w = max([p[0] for s in strokes for p in s], default=30)
    return strokes, w

class Hand:
    def __init__(self, size=46, style='futural', slant=0.16, seed=0, mess=1.0):
        self.size, self.style, self.slant, self.mess = size, style, slant, mess
        self.r = random.Random(seed)
    def word(self, text, x, y):
        """Return (strokes, width) for a word starting at x with baseline y (page px)."""
        f = font(self.style); s = self.size / 100.0; r = self.r
        cx = x; out = []
        base_drift = r.uniform(-2, 2) * self.mess
        for i, ch in enumerate(text):
            if ch == ' ':
                cx += 30 * s; continue
            gs, gw = glyph_strokes(f, ch)
            sc = s * (1 + r.uniform(-.07, .07) * self.mess)
            rot = r.uniform(-.05, .05) * self.mess
            dy = base_drift + r.uniform(-2.5, 2.5) * self.mess
            for st in gs:
                pts = []
                # densify + wobble
                for (ax, ay), (bx, by) in zip(st, st[1:]):
                    n = max(2, int(math.hypot(bx-ax, by-ay) / 6))
                    for k in range(n):
                        t = k / n; px = ax + (bx-ax)*t; py = ay + (by-ay)*t
                        pts.append((px, py))
                pts.append(st[-1])
                ph = r.uniform(0, 6.28)
                res = []
                for j, (px, py) in enumerate(pts):
                    wob = math.sin(j * .35 + ph) * .9 * self.mess
                    qx = px * math.cos(rot) - py * math.sin(rot)
                    qy = px * math.sin(rot) + py * math.cos(rot)
                    X = cx + (qx + qy * self.slant) * sc + wob
                    Y = y - qy * sc + dy + wob * .6
                    res.append((round(X, 1), round(Y, 1)))
                out.append(res)
            cx += (gw * sc) + r.uniform(-1, 2.5) * self.mess + 3 * s
        return out, cx - x
