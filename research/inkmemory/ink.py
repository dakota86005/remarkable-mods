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


def augment(strokes, rng=random):
    """Small, writer-like distortions: slant, stretch, rotation, wobble, pressure drift."""
    shear = rng.uniform(-0.25, 0.25)
    sx = rng.uniform(0.85, 1.15)
    rot = rng.uniform(-0.06, 0.06)
    c, s = math.cos(rot), math.sin(rot)
    x0, y0, x1, y1 = _bbox(strokes)
    h = max(y1 - y0, 1e-6)
    wob = h * rng.uniform(0.0, 0.012)
    pg = rng.uniform(0.85, 1.15)
    out = []
    for st in strokes:
        ns = []
        for x, y, p in st:
            x, y = (x - x0) * sx + shear * (y - y0), y - y0
            x, y = c * x - s * y, s * x + c * y
            x += rng.gauss(0, wob); y += rng.gauss(0, wob)
            ns.append([x, y, None if p is None else min(1.0, p * pg)])
        out.append(ns)
    return out


def featurize(strokes, max_len=320, step=0.04):
    """strokes -> (float32[T, FEAT], T). Scale: word height = 1 (robust to tiny dots)."""
    strokes = [[[float(p[0]), float(p[1]), (None if len(p) < 3 or p[2] is None else float(p[2]))]
                for p in s] for s in strokes if len(s)]
    x0, y0, x1, y1 = _bbox(strokes)
    h = max(y1 - y0, (x1 - x0) * 0.25, 1e-6)
    pts = []
    for s in strokes:
        s = [[(x - x0) / h, (y - y0) / h, p] for x, y, p in s]
        for i, q in enumerate(resample(s, step)):
            pts.append((q[0], q[1], q[2], i == 0))
    if len(pts) > max_len:  # keep shape, thin evenly
        idx = np.linspace(0, len(pts) - 1, max_len).round().astype(int)
        pts = [pts[i] for i in idx]
    f = np.zeros((max(len(pts), 1), FEAT), np.float32)
    lx, ly = pts[0][0], pts[0][1]
    for i, (x, y, p, start) in enumerate(pts):
        f[i] = (x - lx, y - ly, y, 1.0 if start else 0.0, 0.0 if p is None else p, 0.0 if p is None else 1.0)
        lx, ly = x, y
    return f, len(pts)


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
