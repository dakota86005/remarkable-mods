"""Decode Supernote .note TOTALPATH vector strokes (observed on Nomad N6, ANTIALIASING_CONVERT=2)."""
import struct
from dataclasses import dataclass, field

W_UNITS, H_UNITS = 11864, 15819  # physical grid (~10 um), x stored flipped


@dataclass
class Stroke:
    pen: int
    color: int
    thickness: int
    kind: str
    points: list  # (x_px, y_px) in 1404x1872 page pixels
    pressure: list
    tilt: list
    raw_header: tuple = field(repr=False, default=())


def _cstr(b):
    return b.split(b"\0", 1)[0].decode("ascii", "replace")


def parse_totalpath(d, page_w=1404, page_h=1872):
    (n,) = struct.unpack_from("<I", d, 0)
    off, out = 4, []
    for _ in range(n):
        (size,) = struct.unpack_from("<I", d, off)
        r = d[off + 4: off + 4 + size]
        off += 4 + size
        hdr = struct.unpack_from("<12I", r, 0)
        pen, color, thick = hdr[0], hdr[1], hdr[2]
        kind = _cstr(r[48:100])
        i = r.find(b"superNoteNote")
        k = i + 52 + 24
        (npts,) = struct.unpack_from("<I", r, k); k += 4
        raw = struct.unpack_from(f"<{2*npts}i", r, k); k += 8 * npts
        (pc,) = struct.unpack_from("<I", r, k); k += 4
        press = list(struct.unpack_from(f"<{pc}H", r, k)); k += 2 * pc
        (tc,) = struct.unpack_from("<I", r, k); k += 4
        tilt = [(v & 0xFFFF, v >> 16) for v in struct.unpack_from(f"<{tc}I", r, k)]
        pts = []
        for q in range(npts):
            y, x = raw[2 * q], raw[2 * q + 1]
            pts.append(((W_UNITS - x) * page_w / W_UNITS, y * page_h / H_UNITS))
        out.append(Stroke(pen, color, thick, kind, pts, press, tilt, hdr))
    return out


def _seg_dist2(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    qx, qy = ax + t * dx - px, ay + t * dy - py
    return qx * qx + qy * qy


def apply_erasers(strokes, radius_px=6.0):
    """Bake Supernote mask-erasers (color 255) into earlier ink: drop covered
    points and split strokes where they were cut. Returns ink strokes only."""
    ink = []
    for s in strokes:
        if s.color != 255:
            ink.append(s)
            continue
        e = s.points
        segs = list(zip(e, e[1:])) or [(e[0], e[0])]
        xs, ys = [p[0] for p in e], [p[1] for p in e]
        bx0, bx1, by0, by1 = min(xs) - radius_px, max(xs) + radius_px, min(ys) - radius_px, max(ys) + radius_px
        r2 = radius_px * radius_px
        out = []
        for t in ink:
            keep = []
            for i, (x, y) in enumerate(t.points):
                hit = bx0 <= x <= bx1 and by0 <= y <= by1 and any(
                    _seg_dist2(x, y, a[0], a[1], b[0], b[1]) <= r2 for a, b in segs)
                keep.append(not hit)
            if all(keep):
                out.append(t)
                continue
            run = []
            for i, k in enumerate(keep + [False]):
                if k:
                    run.append(i)
                elif run:
                    if len(run) >= 2:
                        out.append(Stroke(t.pen, t.color, t.thickness, t.kind,
                                          [t.points[j] for j in run], [t.pressure[j] for j in run],
                                          [t.tilt[j] for j in run], t.raw_header))
                    run = []
        ink = out
    return ink
