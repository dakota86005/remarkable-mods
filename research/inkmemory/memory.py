"""The reader: recognition by recall, read a line at a time.

Every word Dakota has written (labelled for free by reMarkable's index) becomes a memory:
(ink vector, text, where it was written). For each new word, candidates come from

  1. recall   - nearest past writings in ink space          ("you wrote this on page 12")
  2. lexicon  - nearest known words in text space            (medical list, common English)
  3. letters  - the letter-by-letter CTC reading             (for words never seen before)

and each candidate gets: recall similarity, text similarity, CTC likelihood of the ink.
A line is then read as a whole with a phrase model built from Dakota's own writing
("f/u in 2 wk"), so short abbreviations are judged in context. Weights are fitted
leave-one-page-out over the history, so memory gets a fair test.
The gap between the best and second-best reading is kept as a margin: a small margin on a
look-alike pair (bid/tid, mg/mcg) means "not sure", and the reader says so.
"""
import itertools, math
from collections import defaultdict, Counter
import torch
import torch.nn.functional as F
from data import collate
from ink import encode_text, CHAR_ID, decode_ids

FEATS = ('mem', 'txt', 'ctc')


def greedy_letters(logp, olens):
    out = []
    for row, n in zip(logp.argmax(-1).tolist(), olens.tolist()):
        ids, last = [], 0
        for k in row[:n]:
            if k != last and k != 0: ids.append(k)
            last = k
        out.append(decode_ids(ids))
    return out


def line_key(r, i):
    """Rows with line info share a key per page line; others stand alone."""
    return (r.get('page'), r['line']) if r.get('line') is not None else ('_', i)


def lines_of(rows):
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[line_key(r, i)].append(i)
    return [sorted(g, key=lambda i: (rows[i].get('line_pos', 0), rows[i].get('word', 0))) for g in groups.values()]


class PhraseLM:
    """Bigram model over Dakota's own lines (lower-cased), interpolated with unigrams.
    Pages can be removed again, for leave-one-page-out tuning."""
    def __init__(self, beta=2.0, vocab=50000):
        self.uni, self.bi, self.ctx = Counter(), Counter(), Counter()
        self.N, self.beta, self.V = 0, beta, vocab
        self.by_page = defaultdict(list)

    def add_lines(self, rows, sign=1):
        for g in lines_of(rows):
            toks = ['<s>'] + [rows[i]['text'].lower() for i in g]
            for a, b in zip(toks, toks[1:]):
                self.bi[(a, b)] += sign; self.ctx[a] += sign; self.uni[b] += sign; self.N += sign

    def logp(self, prev, w):
        w, prev = w.lower(), prev.lower()
        pu = (self.uni[w] + 0.1) / (self.N + 0.1 * self.V)
        return math.log((self.bi[(prev, w)] + self.beta * pu) / (self.ctx[prev] + self.beta))


class InkMemory:
    def __init__(self, model, device='cpu', lexicon=(), confusables=None):
        self.m, self.dev = model.eval(), device
        self.z = torch.zeros(0, model.ink.pool.proj.out_features)
        self.texts, self.meta, self.rows = [], [], []
        self.lexicon = sorted({w for w in lexicon if w and all(c in CHAR_ID for c in w)})
        self.conf = confusables or {}
        self.lm = PhraseLM()
        self._ztxt = None; self._vocab = None
        self.w = {'mem': 4.0, 'txt': 2.0, 'ctc': 1.0, 'lm': 0.0}
        self.unsure = 0.5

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
        self.meta += [{k: r.get(k) for k in ('page', 'order', 'doc', 'line')} for r in rows]
        self.rows += rows
        self.lm.add_lines(rows)
        self._ztxt = None

    @torch.no_grad()
    def _text_index(self):
        if self._ztxt is None:
            self._vocab = sorted(set(self.lexicon) | set(self.texts))
            zs = []
            for i in range(0, len(self._vocab), 1024):
                zs.append(self._embed_texts(self._vocab[i:i + 1024]))
            self._ztxt = torch.cat(zs) if zs else torch.zeros(0, self.z.shape[1])
            self._vi = {w: n for n, w in enumerate(self._vocab)}
        return self._vocab, self._ztxt

    @torch.no_grad()
    def _embed_texts(self, words):
        chunk = [encode_text(w) or [CHAR_ID[' ']] for w in words]
        L = max(map(len, chunk))
        ids = torch.tensor([c + [0] * (L - len(c)) for c in chunk], device=self.dev)
        return self.m.text(ids).float().cpu()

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

    @torch.no_grad()
    def candidates(self, rows, k=15, leave_page_out=False):
        """Per word: {candidate: {'src', 'mem', 'txt', 'ctc', 'seen'}}. With leave_page_out,
        memories from the query's own page are hidden (fair tuning on the history itself)."""
        logps, olens, z = self._encode(rows)
        vocab, zt = self._text_index()
        letters = greedy_letters(torch.nn.utils.rnn.pad_sequence(logps, batch_first=True), torch.tensor(olens))
        pages = [m['page'] for m in self.meta]
        by_text = defaultdict(list)
        for j, t in enumerate(self.texts): by_text[t].append(j)
        out = []
        for i, r in enumerate(rows):
            sims = self.z @ z[i] if len(self.texts) else torch.zeros(0)
            if leave_page_out and len(self.texts):
                hide = torch.tensor([p == r.get('page') for p in pages])
                sims = sims.masked_fill(hide, -2.0)
            c = {letters[i]: {'src': 'letters'}}
            if len(sims):
                for j in sims.topk(min(k * 3, len(sims))).indices.tolist():
                    if sims[j] <= -2: break
                    t = self.texts[j]
                    c.setdefault(t, {'src': 'recall'}).setdefault('seen', self.meta[j])
            if len(vocab):
                ts = zt @ z[i]
                for j in ts.topk(min(k, len(ts))).indices.tolist():
                    c.setdefault(vocab[j], {'src': 'lexicon'})
            for t in list(self.conf.get(letters[i], ())):  # always weigh the look-alikes
                c.setdefault(t, {'src': 'look-alike'})
            names = list(c)
            missing = [t for t in names if t not in self._vi]
            zmiss = dict(zip(missing, self._embed_texts(missing))) if missing else {}
            for t in names:
                idx = by_text.get(t, [])
                best = max((sims[j].item() for j in idx), default=0.0)
                c[t]['mem'] = max(best, 0.0)
                c[t]['txt'] = (zt[self._vi[t]] if t in self._vi else zmiss[t]).dot(z[i]).item()
            for t, v in zip(names, self._ctc_nll(logps[i], names).tolist()):
                c[t]['ctc'] = -v
            out.append(c)
        return out

    def base(self, v, w):
        return sum(w[f] * v[f] for f in FEATS)

    def decode(self, rows, cands, w=None, lm=None, beam=8):
        """Read line by line. Returns per word (text, margin, info)."""
        w = w or self.w; lm = lm or self.lm
        out = [None] * len(rows)
        for g in lines_of(rows):
            beams = [(0.0, '<s>', [])]
            for i in g:
                opts = sorted(((self.base(v, w), t) for t, v in cands[i].items()), reverse=True)[:12]
                nb = []
                for sc, prev, path in beams:
                    for b, t in opts:
                        nb.append((sc + b + w.get('lm', 0) * lm.logp(prev, t), t, path + [t]))
                beams = sorted(nb, key=lambda x: -x[0])[:beam]
            best = beams[0][2]
            for pos, i in enumerate(g):
                prev = best[pos - 1] if pos else '<s>'
                s = sorted(((self.base(v, w) + w.get('lm', 0) * lm.logp(prev, t), t) for t, v in cands[i].items()),
                           reverse=True)
                margin = s[0][0] - s[1][0] if len(s) > 1 else 9.0
                pick = best[pos]
                out[i] = (pick, margin, cands[i][pick])
        return out

    def read(self, rows):
        res = self.decode(rows, self.candidates(rows))
        return [(t, m, info, self.is_unsure(t, m)) for t, m, info in res]

    def is_unsure(self, text, margin):
        return margin < self.unsure

    def tune(self, rows=None, grid=(0, 0.5, 1, 2, 4, 8), lm_grid=(0, 0.25, 0.5, 1), flag_rate=0.15):
        """Fit weights leave-one-page-out over the memory itself (or given rows).
        Also sets the 'unsure' margin so about flag_rate of words get flagged."""
        lopo = rows is None
        rows = self.rows if lopo else rows
        if not rows: return self.w, None
        cands = self.candidates(rows, leave_page_out=lopo)
        lm = self.lm
        if lopo:  # phrase model without the page being read: rebuild per page
            lms = {}
            for p in {r.get('page') for r in rows}:
                l2 = PhraseLM(); l2.add_lines([r for r in self.rows if r.get('page') != p]); lms[p] = l2
        best = (-1, None)
        for wm, wt, wl in itertools.product(grid, grid, lm_grid):
            w = {'mem': wm, 'txt': wt, 'ctc': 1.0, 'lm': wl}
            if lopo:
                acc = 0
                for p, l2 in lms.items():
                    idx = [i for i, r in enumerate(rows) if r.get('page') == p]
                    res = self.decode([rows[i] for i in idx], [cands[i] for i in idx], w, l2)
                    acc += sum(t == rows[i]['text'] for (t, _, _), i in zip(res, idx))
            else:
                acc = sum(t == r['text'] for (t, _, _), r in zip(self.decode(rows, cands, w), rows))
            if acc > best[0]: best = (acc, w)
        self.w = best[1]
        res = self.decode(rows, cands, self.w)
        ms = sorted(m for _, m, _ in res)
        self.unsure = ms[int(len(ms) * flag_rate)] if ms else 0.5
        return self.w, best[0] / len(rows)
