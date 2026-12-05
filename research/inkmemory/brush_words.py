"""Cut the BRUSH public dataset (170 writers, sentences, per-point character labels) into words.

Download BRUSH (non-commercial research use) from github.com/brownvc/decoupled-style-descriptors,
unzip, then:
  python brush_words.py --root ~/data/BRUSH --out data/brush_words.jsonl --val data/brush_val.jsonl
Writers are split, not samples: 10 writers are held out for validation.
"""
import argparse, glob, json, os, pickle, random
import numpy as np
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ink import assign_lines


def words_of(sentence, drawing, label):
    char_of_pt = np.asarray(label).argmax(1)
    eos = np.asarray(drawing)[:, 2]
    starts = [0] + [i + 1 for i in np.nonzero(eos)[0][:-1]]
    ends = list(np.nonzero(eos)[0]) + ([len(eos) - 1] if not eos[-1] else [])
    strokes = [(s, e) for s, e in zip(starts, ends) if e >= s]
    # word spans in character indices
    spans, i = [], 0
    for w in sentence.split(' '):
        if w: spans.append((w, i, i + len(w) - 1))
        i += len(w) + 1
    out = []
    for w, a, b in spans:
        sel = []
        for s, e in strokes:
            ch = char_of_pt[s:e + 1]
            if ((ch >= a) & (ch <= b)).mean() > 0.5:  # stroke belongs to this word
                sel.append([[float(x), float(y), None] for x, y in np.asarray(drawing)[s:e + 1, :2]])
        if sel: out.append({'text': w, 'strokes': sel, 'src': 'brush'})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--val', required=True)
    ap.add_argument('--val_writers', type=int, default=10)
    a = ap.parse_args()
    writers = sorted(d for d in os.listdir(a.root) if os.path.isdir(os.path.join(a.root, d)))
    random.Random(0).shuffle(writers)
    held = set(writers[:a.val_writers])
    n = {'train': 0, 'val': 0}
    with open(a.out, 'w') as ft, open(a.val, 'w') as fv:
        for wr in writers:
            for p in glob.glob(os.path.join(a.root, wr, '*')):
                if '_resample' in p: continue
                sentence, drawing, label = pickle.load(open(p, 'rb'))
                ws = words_of(sentence, drawing, label)
                assign_lines(ws)
                for r in ws:
                    r['writer'] = wr
                    k = 'val' if wr in held else 'train'
                    (fv if k == 'val' else ft).write(json.dumps(r) + '\n'); n[k] += 1
    print(n)


if __name__ == '__main__':
    main()
