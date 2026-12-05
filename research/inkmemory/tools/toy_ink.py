"""Fake handwriting for smoke tests only (no real data in the cloud).

Each character is 1-2 random curves; each 'writer' bends them their own way. Words follow a
Zipf law so some repeat a lot, like clinical vocabulary does.
  python tools/toy_ink.py --writers 40 --words 6000 --out data/toy.jsonl
  python tools/toy_ink.py --writers 1 --words 1500 --pages 60 --seed 7 --out data/toy_mine.jsonl
"""
import argparse, json, math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

WORDS = ("the and of to in is for with on was pt bp hr rr bid tid qid prn po iv im sc hx dx tx rx "
         "sob cp ekg cbc bmp cmp tsh a1c ldl ace arb htn dm copd chf cad afib dvt pe uti uri "
         "metoprolol lisinopril metformin atorvastatin amlodipine insulin warfarin apixaban "
         "follow up call labs review plan today note pain fever cough rash nausea fatigue "
         "normal stable improved worse new old left right daily weekly mg ml kg 10 20 5 2.5 "
         "Monday clinic visit refill order check results").split()


def char_templates(rng):
    import ink
    t = {}
    for ch in ink.CHARS[1:]:
        n = 1 if rng.random() < 0.7 else 2
        t[ch] = [[(rng.uniform(0, .6), rng.uniform(0, 1)) for _ in range(4)] for _ in range(n)]
    return t


def bez(c, n=12):
    out = []
    for i in range(n):
        s = i / (n - 1)
        b = [(1 - s) ** 3, 3 * s * (1 - s) ** 2, 3 * s * s * (1 - s), s ** 3]
        out.append((sum(w * p[0] for w, p in zip(b, c)), sum(w * p[1] for w, p in zip(b, c))))
    return out


def writer(rng, base):
    jit = rng.uniform(0.03, 0.12)
    my = {ch: [[(x + rng.gauss(0, jit), y + rng.gauss(0, jit)) for x, y in s] for s in v] for ch, v in base.items()}
    return my, rng.uniform(-.3, .3), rng.uniform(.8, 1.2)


def write(word, w, rng):
    glyphs, slant, wid = w
    strokes, x = [], 0.0
    for ch in word:
        for s in glyphs.get(ch, glyphs['x']):
            s = [(px + rng.gauss(0, .02), py + rng.gauss(0, .02)) for px, py in s]
            strokes.append([[x + (px + slant * (1 - py)) * wid, py, round(rng.uniform(.3, .9), 3)] for px, py in bez(s)])
        x += 0.7 * wid
    return strokes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--writers', type=int, default=40)
    ap.add_argument('--words', type=int, default=6000)
    ap.add_argument('--pages', type=int, default=0)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    base = char_templates(random.Random(123))  # one shared 'alphabet'
    rng = random.Random(a.seed)
    ws = [writer(rng, base) for _ in range(a.writers)]
    p = np.array([1 / (i + 1) ** 1.1 for i in range(len(WORDS))]); p /= p.sum()
    order = rng.sample(WORDS, len(WORDS))
    phrases = [l.split() for l in ("f/u in 2 wk", "call with labs", "pt doing well today", "check bp hr rr",
               "metoprolol 20 mg bid", "no cp no sob", "plan review labs", "start metformin 5 mg",
               "follow up clinic visit", "refill order check results")]
    from ink import assign_lines
    nr = np.random.default_rng(a.seed)
    page_words, i = [], 0
    with open(a.out, 'w') as f:
        while i < a.words:
            line = (phrases[nr.integers(len(phrases))] if nr.random() < 0.5 else
                    [order[nr.choice(len(WORDS), p=p)] for _ in range(nr.integers(2, 6))])
            page = i * a.pages // a.words if a.pages else 0
            ln = sum(1 for w in page_words if w['page'] == f'p{page:03d}' and w['line_pos'] == 0)
            x = 0.0
            for k, word in enumerate(line):
                st = write(word, ws[i % a.writers], rng)
                st = [[[px + x, py + ln * 2.0, pp] for px, py, pp in s] for s in st]
                x = max(p_[0] for s in st for p_ in s) + 0.5
                page_words.append({'text': word, 'strokes': st, 'src': 'toy', 'page': f'p{page:03d}',
                                   'order': page, 'line_pos': k, 'word': i})
                i += 1
        for pg in sorted({w['page'] for w in page_words}):
            assign_lines([w for w in page_words if w['page'] == pg])
        for rec in page_words:
            f.write(json.dumps(rec) + '\n')

if __name__ == '__main__':
    main()
