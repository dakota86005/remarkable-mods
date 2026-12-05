"""Ink memory model: one ink encoder with two heads, plus a text encoder.

  ink  --InkEncoder-->  frames --CTC head-->  letters        (the fallback reader)
                         \--attention pool-->  ink vector    (shared space)
  text --TextEncoder--------------------->    text vector    (shared space)

Trained with CTC + a supervised contrastive loss, so ink of "metoprolol" lands next to
other ink of "metoprolol" AND next to the text "metoprolol". Recognition then works by
recall (memory.py), with the letters head for words never seen before.
"""
import math
import torch
import torch.nn as nn
import torch.nn.functional as F
from ink import FEAT, VOCAB


def sinusoid(T, d, device):
    pos = torch.arange(T, device=device).float()[:, None]
    i = torch.arange(0, d, 2, device=device).float()
    ang = pos / (10000 ** (i / d))
    pe = torch.zeros(T, d, device=device)
    pe[:, 0::2], pe[:, 1::2] = torch.sin(ang), torch.cos(ang)
    return pe


class AttnPool(nn.Module):
    def __init__(self, d, out):
        super().__init__()
        self.q = nn.Parameter(torch.randn(d) / math.sqrt(d))
        self.proj = nn.Linear(d, out)

    def forward(self, h, pad):  # h [B,T,d], pad [B,T] True = padding
        a = (h @ self.q).masked_fill(pad, -1e4).softmax(-1)
        return F.normalize(self.proj((a.unsqueeze(-1) * h).sum(1)), dim=-1)


class InkEncoder(nn.Module):
    def __init__(self, d=192, layers=4, heads=4, emb=128):
        super().__init__()
        self.inp = nn.Linear(FEAT, d)
        # two stride-2 convs: 4x fewer frames, each frame sees roughly a letter stroke
        self.conv = nn.Sequential(
            nn.Conv1d(d, d, 5, stride=2, padding=2), nn.GELU(),
            nn.Conv1d(d, d, 5, stride=2, padding=2), nn.GELU())
        layer = nn.TransformerEncoderLayer(d, heads, d * 4, 0.1, batch_first=True, norm_first=True)
        self.tf = nn.TransformerEncoder(layer, layers)
        self.norm = nn.LayerNorm(d)
        self.ctc = nn.Linear(d, VOCAB)
        self.pool = AttnPool(d, emb)

    @staticmethod
    def out_lengths(lens):
        for _ in range(2):
            lens = (lens + 1) // 2
        return lens

    def forward(self, x, lens):  # x [B,T,FEAT]
        h = self.conv(self.inp(x).transpose(1, 2)).transpose(1, 2)
        olens = self.out_lengths(lens)
        T = h.shape[1]
        pad = torch.arange(T, device=x.device)[None, :] >= olens[:, None]
        h = self.norm(self.tf(h + sinusoid(T, h.shape[-1], x.device), src_key_padding_mask=pad))
        return self.ctc(h).log_softmax(-1), self.pool(h, pad), olens


class TextEncoder(nn.Module):
    def __init__(self, d=160, layers=2, heads=4, emb=128):
        super().__init__()
        self.emb = nn.Embedding(VOCAB, d, padding_idx=0)
        layer = nn.TransformerEncoderLayer(d, heads, d * 4, 0.1, batch_first=True, norm_first=True)
        self.tf = nn.TransformerEncoder(layer, layers)
        self.pool = AttnPool(d, emb)

    def forward(self, ids):  # ids [B,L], 0 = pad
        pad = ids == 0
        h = self.emb(ids) + sinusoid(ids.shape[1], self.emb.embedding_dim, ids.device)
        return self.pool(self.tf(h, src_key_padding_mask=pad), pad)


class InkMemoryModel(nn.Module):
    def __init__(self, **kw):
        super().__init__()
        self.ink = InkEncoder(**kw.get('ink', {}))
        self.text = TextEncoder(**kw.get('text', {}))
        self.logit_scale = nn.Parameter(torch.tensor(math.log(1 / 0.07)))

    def losses(self, x, lens, tgt, tgt_lens, text_ids, groups, w_con=0.5, neg_ids=None):
        """groups: int tensor, same value = same word text (several positives per row)."""
        logp, z_ink, olens = self.ink(x, lens)
        cdev = 'cpu' if logp.device.type == 'mps' else logp.device  # no CTC kernel on Apple GPU
        ctc = F.ctc_loss(logp.transpose(0, 1).float().to(cdev), tgt.to(cdev), olens.to(cdev),
                         tgt_lens.to(cdev), blank=0, reduction='mean', zero_infinity=True).to(logp.device)
        z_txt = self.text(text_ids)
        s = self.logit_scale.exp().clamp(max=100)
        pos = (groups[:, None] == groups[None, :]).float()
        # ink->text and ink->ink (same word, different writing) share one target set
        logits_it = s * z_ink @ z_txt.t()
        if neg_ids is not None and len(neg_ids):
            # look-alike words as extra wrong answers for ink->text (no positives among them)
            z_neg = self.text(neg_ids)
            logits_it_ink = torch.cat([logits_it, s * z_ink @ z_neg.t()], 1)
            pos_ink = torch.cat([pos, torch.zeros(len(x), len(neg_ids), device=x.device)], 1)
        else:
            logits_it_ink, pos_ink = logits_it, pos
        logits_ii = (s * z_ink @ z_ink.t()).masked_fill(torch.eye(len(x), device=x.device, dtype=torch.bool), -1e4)
        pos_ii = pos - torch.eye(len(x), device=x.device)

        def supcon(lg, p):
            lp = lg.log_softmax(-1)
            n = p.sum(-1)
            keep = n > 0
            return -((lp * p).sum(-1)[keep] / n[keep]).mean() if keep.any() else lg.sum() * 0

        con = supcon(logits_it_ink, pos_ink) + supcon(logits_it.t(), pos) + 0.5 * supcon(logits_ii, pos_ii)
        return ctc + w_con * con, {'ctc': ctc.item(), 'con': con.item()}
