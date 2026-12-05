"""Ink samples and the features the model sees.

A sample is one handwritten word:
    {"text": "metoprolol", "strokes": [[[x, y, p], ...], ...], "src": "rm", "page": "...", "order": 12}
x, y in any unit (y grows downward), p = pen pressure in 0..1 or None when the source has none.

.rm v6 ink has no timestamps, so nothing here uses time. Points are resampled at equal arc
length, which also makes BRUSH (timed) and reMarkable ink (untimed) look alike to the model.
"""
import json, math, random
import numpy as np

# Character set shared by the letter decoder and the text encoder.
CHARS = (" 0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
         "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~°±µ→←↑↓☐◦")
CHAR_ID = {c: i + 1 for i, c in enumerate(CHARS)}  # 0 = CTC blank / text pad
VOCAB = len(CHARS) + 1
FEAT = 6  # dx, dy, y_abs, pen_down_start, pressure, has_pressure


def encode_text(s):
    return [CHAR_ID[c] for c in s if c in CHAR_ID]


def decode_ids(ids):
    return ''.join(CHARS[i - 1] for i in ids if 0 < i <= len(CHARS))


def read_jsonl(path):
    with open(path) as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _bbox(strokes):
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    return min(xs), min(ys), max(xs), max(ys)


def resample(stroke, step):
    """Equal arc-length resampling of one stroke (list of [x, y, p])."""
    if len(stroke) == 1:
        return [list(stroke[0])]
    out = [list(stroke[0])]
    carry = 0.0
    for a, b in zip(stroke, stroke[1:]):
        seg = math.dist(a[:2], b[:2])
        if seg == 0:
            continue
        t = step - carry
        while t <= seg:
            f = t / seg
            pa = a[2] if a[2] is not None else None
            pb = b[2] if b[2] is not None else None
            p = None if pa is None or pb is None else pa + (pb - pa) * f
            out.append([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, p])
            t += step
        carry = seg - (t - step)
    if math.dist(out[-1][:2], stroke[-1][:2]) > step * 0.3:
        out.append(list(stroke[-1]))
    return out


def line_frame(row):
    """Put a word in its line's coordinates: x from the word's left edge, y = 0 at the line's
    middle, 1 unit = the line's typical word height. Keeps "o" small and "O" tall, which
    scaling each word to its own height threw away. Rows without line info fall back to
    the word's own box (old behaviour, roughly)."""
    st = [[[float(p[0]), float(p[1]), (None if len(p) < 3 or p[2] is None else float(p[2]))]
           for p in s] for s in row['strokes'] if len(s)]
    x0, y0, x1, y1 = _bbox(st)
    if row.get('line_h'):
        h, mid = float(row['line_h']), float(row['line_mid'])
    else:
        h, mid = max(y1 - y0, (x1 - x0) * 0.25, 1e-6), (y0 + y1) / 2
    return [[[(x - x0) / h, (y - mid) / h, p] for x, y, p in s] for s in st]


def augment(strokes, rng=random):
    """Writer-like distortions in line coordinates: slant, stretch, rotation, wobble, pressure
    drift, plus a little size/baseline error so the model tolerates imperfect line estimates."""
    shear = rng.uniform(-0.25, 0.25)
    sx = rng.uniform(0.85, 1.15)
    sc = rng.uniform(0.9, 1.1)
    dy = rng.uniform(-0.08, 0.08)
    rot = rng.uniform(-0.06, 0.06)
    c, s = math.cos(rot), math.sin(rot)
    wob = rng.uniform(0.0, 0.012)
    pg = rng.uniform(0.85, 1.15)
    out = []
    for st in strokes:
        ns = []
        for x, y, p in st:
            x, y = x * sx + shear * y, y
            x, y = c * x - s * y, s * x + c * y
            ns.append([sc * x + rng.gauss(0, wob), sc * y + dy + rng.gauss(0, wob),
                       None if p is None else min(1.0, p * pg)])
        out.append(ns)
    return out


def points(strokes, max_len=320, step=0.04):
    """Line-frame strokes -> [(x, y, pressure, starts_stroke)], equal arc-length spacing."""
    pts = []
    for s in strokes:
        if not s: continue
        for i, q in enumerate(resample(s, step)):
            pts.append((q[0], q[1], q[2], i == 0))
    if len(pts) > max_len:  # keep shape, thin evenly
        idx = np.linspace(0, len(pts) - 1, max_len).round().astype(int)
        pts = [pts[i] for i in idx]
    return pts


def featurize(strokes, max_len=320, step=0.04):
    """Line-frame strokes (see line_frame) -> (float32[T, FEAT], T)."""
    pts = points(strokes, max_len, step)
    f = np.zeros((max(len(pts), 1), FEAT), np.float32)
    if not pts: return f, 1
    lx, ly = pts[0][0], pts[0][1]
    for i, (x, y, p, start) in enumerate(pts):
        f[i] = (x - lx, y - ly, y, 1.0 if start else 0.0, 0.0 if p is None else p, 0.0 if p is None else 1.0)
        lx, ly = x, y
    return f, len(pts)


def assign_lines(words):
    """words: list of dicts with 'strokes' (page coords). Adds line, line_h, line_mid in place.
    A word joins a line when its vertical centre is within half a typical word height."""
    if not words: return
    boxes = [_bbox(w['strokes']) for w in words]
    hs = sorted(max(b[3] - b[1], 1e-6) for b in boxes)
    typ = hs[len(hs) // 2]
    order = sorted(range(len(words)), key=lambda i: (boxes[i][1] + boxes[i][3]) / 2)
    lines = []
    for i in order:
        c = (boxes[i][1] + boxes[i][3]) / 2
        if lines and abs(c - lines[-1]['c']) < 0.5 * typ:
            L = lines[-1]; L['m'].append(i); L['c'] = sum((boxes[j][1] + boxes[j][3]) / 2 for j in L['m']) / len(L['m'])
        else:
            lines.append({'c': c, 'm': [i]})
    for li, L in enumerate(lines):
        hh = sorted(max(boxes[j][3] - boxes[j][1], 1e-6) for j in L['m'])
        mids = sorted((boxes[j][1] + boxes[j][3]) / 2 for j in L['m'])
        lh = max(hh[len(hh) // 2], 0.5 * typ)   # one tall word can't make a line huge or tiny
        for k, j in enumerate(sorted(L['m'], key=lambda j: boxes[j][0])):
            words[j].update(line=li, line_pos=k, line_h=round(lh, 3), line_mid=round(mids[len(mids) // 2], 3))


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def pick_device():
    import torch
    if torch.cuda.is_available():
        return 'cuda'
    if getattr(torch.backends, 'mps', None) and torch.backends.mps.is_available():
        return 'mps'  # Apple silicon GPU (M-series Macs)
    return 'cpu'
