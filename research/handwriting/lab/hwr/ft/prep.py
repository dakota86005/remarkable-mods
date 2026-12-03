"""Shared preprocessing for the armrest fine-tune: a copy of the functions in ../run_armrest.py
(armrest ink.rs/math.rs port + time reconstruction), importable without side effects."""
import math, statistics, os, glob, re
import numpy as np
from rmscene import read_tree, scene_items as si
@classmethod
def _m(cls, v):
    o = int.__new__(cls, v); o._value_ = v; o._name_ = f'U{v}'; return o
si.PenColor._missing_ = _m
CHARS = " 0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
BLANK = len(CHARS)

def load_points(rm):
    """-> (points by CrdtId, anchored: bool) ; anchored = page has ink in groups anchored to typed text"""
    out = {}; anchored = [False]
    def walk(g):
        for it in g.children.sequence_items():
            v = it.value
            if isinstance(v, si.Group):
                if getattr(v, 'anchor_id', None) is not None and getattr(v.anchor_id, 'value', None) is not None: anchored[0] = True
                walk(v)
            elif isinstance(v, si.Line): out[(it.item_id.part1, it.item_id.part2)] = v.points
    walk(read_tree(open(rm, 'rb')).root); return out, anchored[0]

def calib_k(allpts):
    sp = [b.speed for pts in allpts for b in pts[1:] if b.speed > 0]
    return 360.0 / statistics.median(sp) if sp else 50.0

def build_ink(strokes, k):
    ink, t = [], 0.0; last = None
    for pts in strokes:
        if last is not None: t += 0.1 + math.dist(last, (pts[0].x, pts[0].y)) / 600.0
        st = [(pts[0].x, pts[0].y, t)]
        for a, b in zip(pts, pts[1:]):
            d = math.dist((a.x, a.y), (b.x, b.y)); t += d / (max(b.speed, 1) * k); st.append((b.x, b.y, t))
        ink.append(st); last = (pts[-1].x, pts[-1].y)
    return ink

def normalize(ink, target_height=1.0):
    xs = [p[0] for s in ink for p in s]; ys = [p[1] for s in ink for p in s]; ts = [p[2] for s in ink for p in s]
    h = max(ys) - min(ys); scale = target_height / h if h > 0 else 1.0
    return [[((x - min(xs)) * scale, (y - min(ys)) * scale, t - min(ts)) for x, y, t in s] for s in ink]
def smooth(ink, half_life=0.01, span=3):
    out = []
    for s in ink:
        s2 = list(s)
        for i in range(len(s2)):
            r = min(i, span, len(s2) - 1 - i); cz = s2[i][2]; x = y = w = 0.0
            for p in s2[i - r:i + r + 1]:
                wt = 0.5 ** (abs(p[2] - cz) / half_life); x += p[0] * wt; y += p[1] * wt; w += wt
            s2[i] = (x / w, y / w, s2[i][2])
        out.append(s2)
    return out
def min_distance(ink, d):
    d2 = d * d; out = []
    for s in ink:
        r = [s[0]]; lk = s[0]
        for n in s[1:]:
            if (n[0] - lk[0]) ** 2 + (n[1] - lk[1]) ** 2 >= d2: r.append(n); lk = n
        if s[-1] != lk: r.append(s[-1])
        out.append(r)
    return out
def seg_d2(p0, p1, q):
    if p0 == p1: return (p0[0] - q[0]) ** 2 + (p0[1] - q[1]) ** 2
    ux, uy = p1[0] - p0[0], p1[1] - p0[1]; vx, vy = q[0] - p0[0], q[1] - p0[1]
    t = (ux * vx + uy * vy) / (ux * ux + uy * uy)
    if t <= 0: return vx * vx + vy * vy
    if t >= 1: return (p1[0] - q[0]) ** 2 + (p1[1] - q[1]) ** 2
    px, py = p0[0] + ux * t, p0[1] + uy * t; return (px - q[0]) ** 2 + (py - q[1]) ** 2
def douglas_peucker(ink, d):
    d2 = d * d; out = []
    for s in ink:
        r = []; stack = [(0, len(s) - 1)]
        while stack:
            a, b = stack.pop()
            best = max(((i, seg_d2(s[a][:2], s[b][:2], s[i][:2])) for i in range(a + 1, b)), key=lambda z: z[1], default=None)
            if best and best[1] > d2: stack.append((best[0], b)); stack.append((a, best[0]))
            else: r.append(s[a])
        r.append(s[-1]); out.append(r)
    return out
def encode(ink, maxlen=512):
    n = normalize(ink); n = smooth(n); n = min_distance(n, 0.05); n = douglas_peucker(n, 0.01)
    flat = [(p, i == len(s) - 1) for s in n for i, p in enumerate(s)]
    buf = np.zeros((maxlen, 4), np.float32); last = flat[0][0]
    for i, (p, up) in enumerate(flat[:maxlen]):
        buf[i] = (p[0] - last[0], p[1] - last[1], p[2] - last[2], 1.0 if up else 0.0); last = p
    return buf, min(len(flat), maxlen), len(flat)

def parse_word_strokes(ws):
    out = []
    for entry in ws.split('|')[:-1] if ws.endswith('|') else ws.split('|'):
        ids = []
        for run in filter(None, entry.split(',')):
            a, rest = run.split(':'); c, n = rest.split(';')
            ids += [(int(a), int(c) + k) for k in range(int(n))]
        out.append(ids)
    return out

def greedy(out):
    res, last = [], BLANK
    for row in out:
        m = int(np.argmax(row))
        if m < BLANK and m != last: res.append(CHARS[m])
        last = m
    return ''.join(res)
def lev(a, b):
    p = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        c = [i]
        for j, cb in enumerate(b, 1): c.append(min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (ca != cb)))
        p = c
    return p[-1]
