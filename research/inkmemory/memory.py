"""The reader: recognition by recall.

Every word Dakota has written (labelled for free by reMarkable's index) becomes a memory:
(ink vector, text, where it was written). Reading new ink:

  1. recall   - nearest past writings in ink space          ("you wrote this on page 12")
  2. lexicon  - nearest known words in text space            (medical list, common English)
  3. letters  - the letter-by-letter CTC reading             (for words never seen before)

Each candidate from 1-3 is then scored by how well the letters head can explain the ink
(CTC likelihood) plus its recall and lexicon similarity. The weights are fitted on held-out pages.
"""
import itertools
import numpy as np
import torch
import torch.nn.functional as F
from data import collate
from ink import encode_text, CHAR_ID


def greedy_letters(logp, olens):
    from ink import decode_ids
    out = []
    for row, n in zip(logp.argmax(-1).tolist(), olens.tolist()):
        ids, last = [], 0
        for k in row[:n]:
            if k != last and k != 0: ids.append(k)
            last = k
        out.append(decode_ids(ids))
    return out


class InkMemory:
    def __init__(self, model, device='cpu', lexicon=()):
        self.m, self.dev = model.eval(), device
        self.z = torch.zeros(0, model.ink.pool.proj.out_features)
        self.texts, self.meta = [], []
        self.lexicon = sorted({w for w in lexicon if w and all(c in CHAR_ID for c in w)})
        self._ztxt = None; self._vocab = None
        self.w = {'mem': 4.0, 'txt': 2.0, 'ctc': 1.0}

    @torch.no_grad()
    def _encode(self, rows, bs=256):
        logps, olens, zs = [], [], []
        for i in range(0, len(rows), bs):
            x, lens, *_ = collate(rows[i:i + bs], train=False)
            lp, z, ol = self.m.ink(x.to(self.dev), lens.to(self.dev))
            logps += [lp[j, :ol[j]].float().cpu() for j in range(len(ol))]
            olens += ol.cpu().tolist(); zs.append(z.float().cpu())
        return logps, olens, torch.cat(zs) if zs else torch.zeros(0, self.z.shape[1])

    @torch.no_grad()
    def add(self, rows):
        _, _, z = self._encode(rows)
        self.z = torch.cat([self.z, z]); self.texts += [r['text'] for r in rows]
        self.meta += [{k: r.get(k) for k in ('page', 'order', 'doc')} for r in rows]
        self._ztxt = None

    @torch.no_grad()
    def _text_index(self):
        if self._ztxt is None:
            self._vocab = sorted(set(self.lexicon) | set(self.texts))
            zs = []
            for i in range(0, len(self._vocab), 1024):
                chunk = [encode_text(w) for w in self._vocab[i:i + 1024]]
                L = max(map(len, chunk))
                ids = torch.tensor([c + [0] * (L - len(c)) for c in chunk], device=self.dev)
                zs.append(self.m.text(ids).float().cpu())
            self._ztxt = torch.cat(zs) if zs else torch.zeros(0, self.z.shape[1])
        return self._vocab, self._ztxt

    @staticmethod
    def _ctc_nll(lp, cands):
        """Per-character negative log likelihood of each candidate under one word's letters."""
        ids = [encode_text(c) or [CHAR_ID[' ']] for c in cands]
        T = lp.shape[0]
        tgt = torch.tensor(list(itertools.chain(*ids)))
        nll = F.ctc_loss(lp[:, None, :].expand(T, len(ids), lp.shape[-1]), tgt,
                         torch.full((len(ids),), T), torch.tensor([len(i) for i in ids]),
                         blank=0, reduction='none', zero_infinity=True)
        return nll / torch.tensor([len(i) + 1.0 for i in ids])

    def candidates(self, rows, k=15):
        logps, olens, z = self._encode(rows)
        vocab, zt = self._text_index()
        letters = greedy_letters(torch.nn.utils.rnn.pad_sequence(logps, batch_first=True),
                                 torch.tensor(olens))
        out = []
        for i in range(len(rows)):
            c = {letters[i]: {'src': 'letters'}}
            if len(self.texts):
                sims = self.z @ z[i]
                for j in sims.topk(min(k * 3, len(sims))).indices.tolist():
                    t = self.texts[j]
                    if t not in c or 'mem' not in c[t]:
                        c.setdefault(t, {'src': 'recall'})
                        c[t]['mem'] = max(c[t].get('mem', -1), sims[j].item())
                        c[t].setdefault('seen', self.meta[j])
            if len(vocab):
                ts = zt @ z[i]
                for j in ts.topk(min(k, len(ts))).indices.tolist():
                    c.setdefault(vocab[j], {'src': 'lexicon'})
            # fill the missing similarities so every candidate is scored on the same terms
            names = list(c)
            vi = {w: n for n, w in enumerate(vocab)}
            for t in names:
                if 'mem' not in c[t]:
                    idx = [j for j, tt in enumerate(self.texts) if tt == t]
                    c[t]['mem'] = (self.z[idx] @ z[i]).max().item() if idx else 0.0
                if t in vi: c[t]['txt'] = (zt[vi[t]] @ z[i]).item()
                else: c[t]['txt'] = self.m.text(torch.tensor([encode_text(t) or [1]], device=self.dev)).float().cpu()[0].dot(z[i]).item()
            nll = self._ctc_nll(logps[i], names)
            for t, v in zip(names, nll.tolist()):
                c[t]['ctc'] = -v
            out.append(c)
        return out

    def score(self, c, w=None):
        w = w or self.w
        return sorted(((w['mem'] * v['mem'] + w['txt'] * v['txt'] + w['ctc'] * v['ctc'], t, v)
                       for t, v in c.items()), key=lambda s: -s[0])

    def read(self, rows):
        return [self.score(c)[0] for c in self.candidates(rows)]

    def tune(self, rows, grid=(0, 0.5, 1, 2, 4, 8)):
        """Fit the three weights on labelled held-out words (exact-match accuracy)."""
        cands = self.candidates(rows)
        best = (-1, None)
        for wm, wt in itertools.product(grid, grid):
            w = {'mem': wm, 'txt': wt, 'ctc': 1.0}
            acc = sum(self.score(c, w)[0][1] == r['text'] for c, r in zip(cands, rows))
            if acc > best[0]: best = (acc, w)
        self.w = best[1]
        return best[1], best[0] / max(len(rows), 1)
