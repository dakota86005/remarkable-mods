# Adds the few symbols the app needs (→ ← ✓ ○ ⌫) to the bundled fonts, drawn as plain outlines,
# because the Latin subsets of Newsreader and Libre Franklin don't have them.
#   python3 harness/add_glyphs.py ui/fonts/*.ttf
import sys, math
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen


def poly(pen, pts):
    pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def ring(pen, cx, cy, r, w, n=40):
    outer = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    inner = [(cx + (r - w) * math.cos(2 * math.pi * i / n), cy + (r - w) * math.sin(2 * math.pi * i / n)) for i in range(n)]
    poly(pen, [(round(x), round(y)) for x, y in reversed(outer)])        # clockwise = filled
    poly(pen, [(round(x), round(y)) for x, y in inner])                  # counter-clockwise = hole


def stroke(pen, a, b, w):
    (x1, y1), (x2, y2) = a, b
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    pts = [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]
    pts = [(round(x), round(y)) for x, y in pts]
    # make it clockwise
    area = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
    poly(pen, pts if area < 0 else list(reversed(pts)))


def add(font, cp, name, draw, adv):
    gs = font.getGlyphOrder()
    if name in gs:
        return
    pen = TTGlyphPen(None)
    draw(pen)
    g = pen.glyph()
    order = gs + [name]
    font.setGlyphOrder(order)
    font['glyf'].glyphOrder = order
    font['glyf'].glyphs[name] = g
    font['hmtx'][name] = (adv, 0)
    g.recalcBounds(font['glyf'])
    for t in font['cmap'].tables:
        if t.isUnicode():
            t.cmap[cp] = name


def main(paths):
    for p in paths:
        f = TTFont(p)
        upm = f['head'].unitsPerEm
        cap = getattr(f['OS/2'], 'sCapHeight', 0) or int(upm * 0.7)
        bold = f['OS/2'].usWeightClass >= 600
        w = int(upm * (0.085 if bold else 0.06))           # stroke weight
        mid = cap // 2
        A = int(upm * 0.9)                                   # advance for arrows
        h = int(cap * 0.32)                                  # arrowhead half-height

        def right(pen):
            x0, x1 = int(upm * 0.08), A - int(upm * 0.08)
            poly(pen, [(x0, mid + w // 2), (x1 - h, mid + w // 2), (x1 - h, mid + h), (x1, mid), (x1 - h, mid - h), (x1 - h, mid - w // 2), (x0, mid - w // 2)][::-1])

        def left(pen):
            x0, x1 = int(upm * 0.08), A - int(upm * 0.08)
            poly(pen, [(x1, mid + w // 2), (x0 + h, mid + w // 2), (x0 + h, mid + h), (x0, mid), (x0 + h, mid - h), (x0 + h, mid - w // 2), (x1, mid - w // 2)])

        def tick(pen):
            s = cap
            stroke(pen, (int(s * 0.12), int(s * 0.48)), (int(s * 0.4), int(s * 0.14)), int(w * 1.2))
            stroke(pen, (int(s * 0.36), int(s * 0.12)), (int(s * 0.95), int(s * 0.92)), int(w * 1.2))

        def circle(pen):
            r = int(cap * 0.38)
            ring(pen, r + int(upm * 0.08), mid, r, max(30, int(w * 0.8)))

        def backspace(pen):
            x0, x1, t, b = int(upm * 0.06), int(upm * 1.1), int(cap * 0.9), int(cap * 0.1)
            ww = max(30, int(w * 0.8))
            outer = [(x0, mid), (x0 + (t - b) // 2, t), (x1, t), (x1, b), (x0 + (t - b) // 2, b)]
            inner = [(x0 + ww * 2, mid), (x0 + (t - b) // 2 + ww // 2, b + ww), (x1 - ww, b + ww), (x1 - ww, t - ww), (x0 + (t - b) // 2 + ww // 2, t - ww)]
            poly(pen, outer)
            poly(pen, inner)
            cx, cy, d = (x0 + x1) // 2 + int(upm * 0.08), mid, int(cap * 0.2)
            stroke(pen, (cx - d, cy - d), (cx + d, cy + d), ww)
            stroke(pen, (cx - d, cy + d), (cx + d, cy - d), ww)

        add(f, 0x2192, 'arrowright.ynab', right, A)
        add(f, 0x2190, 'arrowleft.ynab', left, A)
        add(f, 0x2713, 'check.ynab', tick, int(cap * 1.05))
        add(f, 0x25CB, 'circle.ynab', circle, int(cap * 0.76 + upm * 0.16))
        add(f, 0x232B, 'backspace.ynab', backspace, int(upm * 1.2))
        f['maxp'].numGlyphs = len(f.getGlyphOrder())
        f.save(p)
        print('glyphs added to', p)


if __name__ == '__main__':
    main(sys.argv[1:])
