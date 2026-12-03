"""Build a synthetic handwritten library shaped exactly like xochitl's data.

Outputs (in OUT dir):
  corpus.json          notebooks, pages (date, template), words (ink text, recognised text,
                       line, CRDT stroke ids, bbox), structural marks (underline, box, checkbox,
                       tick, strike, arrow), and every stroke's points in page units (1404x1872)
  rm-search-index.db   same FTS5 schema as the tablet, one row per page, wordStrokes encoded
                       like the real thing ("1:120;6,|1:126;3,|")
  pages/<pageId>.png   the page rendered as ink on its template at 1620x2160 (Paper Pro screen)
Usage: python3 synth_corpus.py OUT
"""
import json, math, os, random, sqlite3, sys, uuid, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hand import Hand
from library_text import NOTEBOOKS, PAGES

PW, PH = 1404, 1872          # notebook page units (xochitl .content customZoomPageWidth/Height)
SW, SH = 1620, 2160          # Paper Pro screen
S = SW / PW
LEFT, TOP, LINE = 150, 230, 96

def uid(seed):
    return str(uuid.UUID(int=random.Random(seed).getrandbits(128), version=4))

def chaikin(pts, n=1):
    for _ in range(n):
        if len(pts) < 3: return pts
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            out += [(.75*a[0]+.25*b[0], .75*a[1]+.25*b[1]), (.25*a[0]+.75*b[0], .25*a[1]+.75*b[1])]
        out.append(pts[-1]); pts = out
    return [(round(x, 1), round(y, 1)) for x, y in pts]

def parse_word(w):
    if w.startswith('{') and '|' in w:
        ink, rec = w[1:].split('}')[0].split('|')
        tail = w.split('}')[1] if '}' in w else ''
        return ink + tail, rec + tail
    return w, w

class PageBuilder:
    def __init__(self, seed, base_counter=16):
        self.counter = base_counter        # real pages start around 1:16
        self.strokes = {}                  # "1:n" -> points
        self.words, self.marks = [], []
        self.seed = seed
    def add_stroke(self, pts, author=1, counter=None):
        c = counter if counter is not None else self.counter
        key = f"{author}:{c}"
        self.strokes[key] = chaikin(pts, 1)
        if counter is None: self.counter += 1
        return key
    def write(self, text, x, y, hand, line, kind='body', later=None):
        """Write words; returns end x. later=counter base for annotations written afterwards."""
        for raw in text.split():
            ink, rec = parse_word(raw)
            strokes, w = hand.word(ink, x, y)
            ids = []
            for st in strokes:
                if later is not None:
                    ids.append(self.add_stroke(st, counter=later[0])); later[0] += 1
                else:
                    ids.append(self.add_stroke(st))
            xs = [p[0] for s in strokes for p in s] or [x]; ys = [p[1] for s in strokes for p in s] or [y]
            self.words.append({"ink": ink, "rec": rec, "line": line, "kind": kind, "strokes": ids,
                               "bbox": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]})
            x += w + hand.size * .42
        return x

def build_page(nb, pidx, date, template, lines, seed):
    r = random.Random(seed)
    pb = PageBuilder(seed)
    body = Hand(size=40, style='futural', slant=.17, seed=seed, mess=1.15)
    head = Hand(size=54, style='futural', slant=.12, seed=seed+1, mess=1.0)
    small = Hand(size=30, style='futural', slant=.22, seed=seed+2, mess=1.3)
    later = [600 + r.randint(0, 40)]   # margin notes were written after the page (higher counters)
    y = TOP; line = 0
    for raw in lines:
        if raw.startswith('> '):
            # a margin note, written later, small, offset to the right under the previous line
            x0 = PW - 620
            pb.write(raw[2:], x0, y - LINE * .35, small, line, kind='margin', later=later)
            pb.marks.append({"type": "margin", "line": line})
            y += LINE * .45; line += 1
            continue
        y += LINE
        x = LEFT
        if raw.startswith('# '):
            x_end = pb.write(raw[2:], x, y, head, line, kind='heading')
            yy = y + 14
            pts = [(x - 6, yy + r.uniform(-2, 2)), ((x + x_end) / 2, yy + r.uniform(-3, 3)), (x_end, yy + r.uniform(-4, 2))]
            dense = []
            for a, b in zip(pts, pts[1:]):
                for k in range(12): dense.append((a[0] + (b[0]-a[0])*k/12, a[1] + (b[1]-a[1])*k/12))
            dense.append(pts[-1])
            uid_ = pb.add_stroke(dense)
            pb.marks.append({"type": "underline", "line": line, "stroke": uid_})
            # as on real pages: the recogniser folds the underline into the heading's last word
            if r.random() < .6: pb.words[-1]["strokes"].append(uid_)
            y += 18; line += 1; continue
        kind = 'body'
        if raw.startswith('[] ') or raw.startswith('[x] '):
            ticked = raw.startswith('[x]'); raw = raw.split('] ', 1)[1]
            bx, by, bs = x, y - 30, 30
            box = [(bx, by), (bx + bs, by + 1), (bx + bs + 1, by + bs), (bx, by + bs + 1), (bx, by)]
            dense = [p for a, b in zip(box, box[1:]) for p in [(a[0]+(b[0]-a[0])*k/8 + r.uniform(-.8,.8), a[1]+(b[1]-a[1])*k/8 + r.uniform(-.8,.8)) for k in range(8)]]
            # real hand-drawn squares are often two strokes (an L and a reversed L)
            if r.random() < .5:
                half = len(dense) // 2
                m = {"type": "checkbox", "line": line, "stroke": pb.add_stroke(dense[:half + 1]), "ticked": ticked}
                pb.add_stroke(dense[half:])
            else:
                m = {"type": "checkbox", "line": line, "stroke": pb.add_stroke(dense), "ticked": ticked}
            if ticked:
                m["tick"] = pb.add_stroke([(bx + 5, by + 14), (bx + 13, by + 26), (bx + 38, by - 12)])
            pb.marks.append(m); x += 56; kind = 'task'
        elif raw.startswith('~~'):
            raw = raw[2:]; kind = 'struck'
        elif raw.startswith('-> '):
            raw = raw[3:]
            a = [(x, y - 14), (x + 46, y - 16)]; h = [(x + 34, y - 26), (x + 47, y - 16), (x + 33, y - 5)]
            pb.marks.append({"type": "arrow", "line": line, "strokes": [pb.add_stroke(a), pb.add_stroke(h)]})
            x += 70; kind = 'arrow'
        elif raw.startswith('[box] '):
            raw = raw[6:]; kind = 'boxed'
        first = len(pb.words)
        x_end = pb.write(raw, x, y, body, line, kind=kind)
        ws = pb.words[first:]
        if kind == 'struck' and ws:
            x0, x1 = ws[0]["bbox"][0] - 8, ws[-1]["bbox"][2] + 8; yy = y - 16
            pb.marks.append({"type": "strike", "line": line, "stroke": pb.add_stroke([(x0 + k*(x1-x0)/20, yy + r.uniform(-2, 2)) for k in range(21)])})
        if kind == 'boxed' and ws:
            x0 = min(w["bbox"][0] for w in ws) - 22; x1 = max(w["bbox"][2] for w in ws) + 22
            y0 = min(w["bbox"][1] for w in ws) - 20; y1 = max(w["bbox"][3] for w in ws) + 20
            box = [(x0, y0), (x1, y0 + 2), (x1 + 2, y1), (x0 - 1, y1 + 1), (x0 + 3, y0 - 2)]
            dense = [p for a, b in zip(box, box[1:]) for p in [(a[0]+(b[0]-a[0])*k/20, a[1]+(b[1]-a[1])*k/20) for k in range(20)]]
            pb.marks.append({"type": "box", "line": line, "stroke": pb.add_stroke(dense)})
        line += 1
    return pb

def encode_word_strokes(ids):
    """['1:20','1:21','1:23'] -> '1:20;2,1:23;1,' (runs of consecutive counters)."""
    runs = []
    for key in ids:
        a, c = map(int, key.split(':'))
        if runs and runs[-1][0] == a and runs[-1][1] + runs[-1][2] == c: runs[-1][2] += 1
        else: runs.append([a, c, 1])
    return ''.join(f"{a}:{c};{n}," for a, c, n in runs)

def render(page, path, template):
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (SW, SH), 'white'); d = ImageDraw.Draw(img)
    if template == 'Lined':
        for k in range(TOP + LINE, PH - 60, LINE): d.line([(0, (k + 8) * S), (SW, (k + 8) * S)], fill=(206, 206, 206), width=2)
    elif template.startswith('Dots'):
        for yy in range(60, PH, 52):
            for xx in range(52, PW, 52): d.ellipse([xx*S-2, yy*S-2, xx*S+2, yy*S+2], fill=(175, 175, 175))
    elif template == 'Grid':
        for k in range(0, PW, 52): d.line([(k*S, 0), (k*S, SH)], fill=(222, 222, 222), width=1)
        for k in range(0, PH, 52): d.line([(0, k*S), (SW, k*S)], fill=(222, 222, 222), width=1)
    for key, pts in page["strokes"].items():
        if len(pts) > 1: d.line([(x*S, y*S) for x, y in pts], fill=(22, 22, 28), width=4, joint='curve')
    img.save(path)

def main(out):
    os.makedirs(os.path.join(out, 'pages'), exist_ok=True)
    corpus = {"notebooks": [], "pages": []}
    dbp = os.path.join(out, 'rm-search-index.db')
    if os.path.exists(dbp): os.remove(dbp)
    db = sqlite3.connect(dbp)
    db.execute("""CREATE VIRTUAL TABLE search USING fts5(entryId, pageId, handwrittenText, authorMap UNINDEXED, wordStrokes UNINDEXED, digitalText, title, tags, type, tokenize="unicode61 categories 'L* M* N* Cf Co P* S*'")""")
    db.execute("CREATE TABLE generation (id INTEGER PRIMARY KEY, value INTEGER)")
    db.execute("CREATE TABLE version (id INTEGER PRIMARY KEY, value INTEGER)")
    db.execute("INSERT INTO version VALUES (42, 9)")
    seed = 7
    for nid, title, folder, tmpl in NOTEBOOKS:
        doc = uid('doc' + nid)
        pages = PAGES.get(nid, [])
        corpus["notebooks"].append({"key": nid, "id": doc, "title": title, "folder": folder, "template": tmpl, "pageCount": len(pages)})
        for i, (date, template, lines) in enumerate(pages):
            seed += 1
            pid = uid(f'page{nid}{i}')
            pb = build_page(nid, i, date, template, lines, seed)
            # line text, recognised
            by_line = {}
            for w in pb.words: by_line.setdefault(w["line"], []).append(w["rec"])
            text = '\n'.join(' '.join(by_line[k]) for k in sorted(by_line))
            ws = ''.join(encode_word_strokes(w["strokes"]) + '|' for w in pb.words)
            db.execute("INSERT INTO search (entryId, pageId, handwrittenText, authorMap, wordStrokes, digitalText, tags, type) VALUES (?,?,?,?,?,?,?,?)",
                       (doc, pid, text, '', ws, '', '', 1))
            ms = int(datetime.datetime.fromisoformat(date + 'T21:30:00+00:00').timestamp() * 1000) + seed * 6113
            page = {"id": pid, "doc": doc, "nb": nid, "index": i, "date": date, "modified": ms, "template": template,
                    "words": pb.words, "marks": pb.marks, "strokes": pb.strokes, "text": text}
            corpus["pages"].append(page)
            render(page, os.path.join(out, 'pages', pid + '.png'), template)
    db.execute("INSERT INTO generation VALUES (42, ?)", (1796232654437241655,))
    db.commit(); db.close()
    json.dump(corpus, open(os.path.join(out, 'corpus.json'), 'w'))
    print(len(corpus["notebooks"]), 'notebooks', len(corpus["pages"]), 'pages ->', out)

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'out')
