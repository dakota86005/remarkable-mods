"""Forger-lite: new words in your hand, spliced from your own letters.

1. Read your history words with the fine-tuned model; keep the ones it reads exactly right.
2. Force-align each word's letters to its ink (CTC Viterbi), and cut the ink between letters.
   That gives a glyph bank: every 'a', 'm', '/' you have written, in line coordinates.
3. Compose words you may never have written (drug names, the medical lexicon) from those
   glyphs: joined where your pen was joined, lifted where it lifted, with your spacing.

  python tools/forger_lite.py --model runs/mine/model.pt --words data/mine_history.jsonl \
      --vocab lexicon/medical.txt copybook/prompts.txt --per_word 4 --out data/forger.jsonl
Training only. Prints counts, never note text.
"""
import argparse, json, os, random, sys
from collections import defaultdict
import numpy as np
import torch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ink import read_jsonl, line_frame, points, featurize, encode_text, CHAR_ID, pick_device
from model import InkMemoryModel
from memory import greedy_letters

DOWN = 4  # input points per encoder frame (two stride-2 convs)


def viterbi(logp, tgt):
    """CTC forced alignment. logp [T, V] (numpy), tgt [L] -> frame index of each letter (first, last)."""
    T, L = logp.shape[0], len(tgt)
    ext = [0]
    for t in tgt: ext += [t, 0]
    S = len(ext)
    NEG = -1e9
    D = np.full((T, S), NEG); B = np.zeros((T, S), np.int64)
    D[0, 0] = logp[0, 0]
    if S > 1: D[0, 1] = logp[0, ext[1]]
    for t in range(1, T):
        for s in range(S):
            cands = [(D[t - 1, s], s)]
            if s > 0: cands.append((D[t - 1, s - 1], s - 1))
            if s > 1 and ext[s] != 0 and ext[s] != ext[s - 2]: cands.append((D[t - 1, s - 2], s - 2))
            v, b = max(cands)
            D[t, s] = v + logp[t, ext[s]]; B[t, s] = b
    s = S - 1 if S == 1 or D[T - 1, S - 1] >= D[T - 1, S - 2] else S - 2
    path = [0] * T
    for t in range(T - 1, -1, -1):
        path[t] = s; s = B[t, s]
    spans = [[None, None] for _ in range(L)]
    for t, s in enumerate(path):
        if s % 2 == 1:
            k = s // 2
            if spans[k][0] is None: spans[k][0] = t
            spans[k][1] = t
    return spans if all(a is not None for a, _ in spans) else None


def cut_glyphs(pts, spans, n_frames):
    """Cut points between letters: midway between one letter's last frame and the next one's first."""
    bounds = [0]
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        bounds.append(int(round((a1 + b0 + 1) / 2 * DOWN)))
    bounds.append(len(pts))
    out = []
    for lo, hi in zip(bounds, bounds[1:]):
        g = pts[lo:hi]
        if len(g) < 2: return None
        out.append(g)
    return out


def build_bank(model, rows, dev):
    bank = defaultdict(list)
    model.eval(); used = 0
    with torch.no_grad():
        for r in rows:
            text = r['text']
            if len(text) < 2 or not all(c in CHAR_ID for c in text): continue
            st = line_frame(r)
            f, n = featurize(st)
            lp, _, ol = model.ink(torch.from_numpy(f)[None].to(dev), torch.tensor([n]).to(dev))
            if greedy_letters(lp, ol)[0] != text: continue  # only words it reads right
            lp = lp[0, :ol[0]].float().cpu().numpy()
            spans = viterbi(lp, encode_text(text))
            if not spans: continue
            g = cut_glyphs(points(st), spans, lp.shape[0])
            if not g: continue
            used += 1
            for k, (ch, pts) in enumerate(zip(text, g)):
                x0 = min(p[0] for p in pts)
                pos = 'first' if k == 0 else 'last' if k == len(text) - 1 else 'mid'
                bank[ch].append({'pts': [(x - x0, y, p, s) for x, y, p, s in pts], 'pos': pos})
    return bank, used


def compose(word, bank, rng):
    strokes, cur, x = [], None, 0.0
    for k, ch in enumerate(word):
        pos = 'first' if k == 0 else 'last' if k == len(word) - 1 else 'mid'
        opts = [g for g in bank.get(ch, []) if g['pos'] == pos] or bank.get(ch)
        if not opts: return None
        g = rng.choice(opts)['pts']
        gap = rng.uniform(0.02, 0.10) if k else 0.0
        width = max(p[0] for p in g)
        for i, (px, py, pp, start) in enumerate(g):
            pt = [x + gap + px, py, pp]
            if cur is None or start or (i == 0 and rng.random() < 0.5):
                cur = [pt]; strokes.append(cur)  # lift, or keep your own pen lift
            else:
                cur.append(pt)                    # joined, as your pen was
        x += gap + width
    return strokes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--words', nargs='+', required=True, help='labelled own-ink jsonl (history only!)')
    ap.add_argument('--vocab', nargs='+', required=True, help='word lists or prompts.txt')
    ap.add_argument('--per_word', type=int, default=4)
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    dev = pick_device()
    model = InkMemoryModel().to(dev)
    model.load_state_dict(torch.load(a.model, map_location=dev)['model'])
    rows = [r for p in a.words for r in read_jsonl(p)]
    bank, used = build_bank(model, rows, dev)
    vocab = set()
    for p in a.vocab:
        for line in open(p):
            if line.startswith('#'): continue
            vocab.update(w.strip(',.;:()') for w in line.split())
    vocab = sorted(w for w in vocab if w and all(c in CHAR_ID for c in w))
    rng = random.Random(a.seed); n = skipped = 0
    with open(a.out, 'w') as f:
        for w in vocab:
            for _ in range(a.per_word):
                st = compose(w, bank, rng)
                if not st: skipped += 1; break
                f.write(json.dumps({'text': w, 'strokes': st, 'src': 'forger', 'line_h': 1.0, 'line_mid': 0.0}) + '\n')
                n += 1
    print(f'glyph bank from {used}/{len(rows)} words: {len(bank)} characters, '
          f'{sum(map(len, bank.values()))} glyphs; wrote {n} spliced words ({skipped} words lacked a letter)')


if __name__ == '__main__':
    main()
