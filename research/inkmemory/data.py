"""Datasets and batching. Batches are built so the same word appears more than once
(two writings of "bid" in one batch), which is what the contrastive loss learns from."""
import random
from collections import defaultdict
import numpy as np
import torch
from ink import read_jsonl, featurize, augment, encode_text, line_frame


def load(paths, min_chars=1, max_chars=24):
    out = []
    for spec in paths:  # "file.jsonl" or "file.jsonl*3" (repeat weight)
        path, _, w = spec.partition('*')
        rows = [r for r in read_jsonl(path)
                if min_chars <= len(encode_text(r['text'])) <= max_chars and r['strokes']]
        out += rows * int(w or 1)
    return out


class PairBatcher:
    def __init__(self, rows, batch=128, pairs=40, seed=0):
        self.rows, self.batch, self.pairs = rows, batch, pairs
        self.rng = random.Random(seed)
        by = defaultdict(list)
        for i, r in enumerate(rows):
            by[r['text']].append(i)
        self.multi = [v for v in by.values() if len(v) > 1]

    def __iter__(self):
        n = len(self.rows)
        for _ in range(max(1, n // self.batch)):
            idx = []
            for v in self.rng.sample(self.multi, min(self.pairs, len(self.multi))):
                idx += self.rng.sample(v, 2)
            idx += [self.rng.randrange(n) for _ in range(self.batch - len(idx))]
            yield [self.rows[i] for i in idx]


_CONF = None


def _confusables():
    global _CONF
    if _CONF is None:
        import confusables
        _CONF = confusables.load()
    return _CONF


def _pad(seqs):
    L = max([len(t) for t in seqs] + [1])
    ids = np.zeros((len(seqs), L), np.int64)
    for i, t in enumerate(seqs): ids[i, :len(t)] = t
    return torch.from_numpy(ids)


def collate(rows, train=True, max_len=320):
    """-> x, lens, ctc targets, target lens, text ids, groups, look-alike negative ids, texts"""
    feats, lens, tgts, tlens, texts = [], [], [], [], []
    for r in rows:
        st = line_frame(r)
        if train: st = augment(st)
        f, n = featurize(st, max_len)
        feats.append(f); lens.append(n)
        t = encode_text(r['text']); tgts += t; tlens.append(len(t)); texts.append(r['text'])
    T = max(lens)
    x = np.zeros((len(rows), T, feats[0].shape[1]), np.float32)
    for i, f in enumerate(feats):
        x[i, :len(f)] = f
    L = max(tlens)
    ids = np.zeros((len(rows), L), np.int64)
    off = 0
    for i, n in enumerate(tlens):
        ids[i, :n] = tgts[off:off + n]; off += n
    gid = {t: k for k, t in enumerate(dict.fromkeys(texts))}
    # hard negatives: look-alikes of words in this batch that aren't in it ("tid" for "bid")
    conf = _confusables()
    negs = sorted({n for t in set(texts) for n in conf.get(t, ()) if n not in gid})
    neg_ids = _pad([encode_text(n) for n in negs]) if negs else torch.zeros(0, 1, dtype=torch.long)
    return (torch.from_numpy(x), torch.tensor(lens), torch.tensor(tgts), torch.tensor(tlens),
            torch.from_numpy(ids), torch.tensor([gid[t] for t in texts]), neg_ids, texts)
