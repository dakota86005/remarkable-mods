"""Train the ink memory model.

  python train.py --train data/brush_words.jsonl data/toy.jsonl --val data/val.jsonl --out runs/base
  python train.py --init runs/base/model.pt --train data/mine_train.jsonl*4 data/brush_words.jsonl ...

Works on CPU for smoke tests; on an M-series Mac it uses the Apple GPU (mps); on NVIDIA, CUDA + bf16.
"""
import argparse, json, os, time
import torch
from data import load, PairBatcher, collate
from model import InkMemoryModel
from memory import greedy_letters
from ink import lev, pick_device


def evaluate(model, rows, dev, bs=128):
    model.eval(); ed = n = ok = 0
    with torch.no_grad():
        for i in range(0, len(rows), bs):
            x, lens, *_, texts = collate(rows[i:i + bs], train=False)
            logp, _, olens = model.ink(x.to(dev), lens.to(dev))
            for hyp, ref in zip(greedy_letters(logp, olens), texts):
                ed += lev(hyp, ref); n += len(ref); ok += hyp == ref
    model.train()
    return {'cer': ed / max(n, 1), 'word_acc': ok / max(len(rows), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--train', nargs='+', required=True)
    ap.add_argument('--val', nargs='*', default=[])
    ap.add_argument('--out', required=True)
    ap.add_argument('--init')
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--batch', type=int, default=128)
    ap.add_argument('--lr', type=float, default=5e-4)
    ap.add_argument('--w_con', type=float, default=0.5)
    ap.add_argument('--max_steps', type=int, default=0)
    a = ap.parse_args()
    dev = pick_device()
    os.makedirs(a.out, exist_ok=True)
    rows = load(a.train); val = load(a.val) if a.val else []
    print(f'train {len(rows)} words, val {len(val)}, device {dev}', flush=True)
    model = InkMemoryModel().to(dev)
    if a.init:
        model.load_state_dict(torch.load(a.init, map_location=dev)['model'])
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    steps = a.epochs * max(1, len(rows) // a.batch)
    if a.max_steps: steps = min(steps, a.max_steps)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=steps, pct_start=0.05)
    step, best, t0 = 0, 9.0, time.time()
    log = open(os.path.join(a.out, 'log.jsonl'), 'a')
    for ep in range(a.epochs):
        for batch in PairBatcher(rows, a.batch, seed=ep):
            x, lens, tgt, tl, ids, groups, _ = collate(batch)
            with torch.autocast(dev, dtype=torch.bfloat16, enabled=dev == 'cuda'):
                loss, parts = model.losses(x.to(dev), lens.to(dev), tgt.to(dev), tl.to(dev),
                                           ids.to(dev), groups.to(dev), a.w_con)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step(); step += 1
            if step % 50 == 0:
                print(f'ep {ep} step {step}/{steps} {parts} {time.time() - t0:.0f}s', flush=True)
            if step >= steps: break
        m = evaluate(model, val, dev) if val else {}
        rec = {'epoch': ep, 'step': step, **parts, **{'val_' + k: v for k, v in m.items()}}
        print(rec, flush=True); log.write(json.dumps(rec) + '\n'); log.flush()
        state = {'model': model.state_dict(), 'epoch': ep}
        torch.save(state, os.path.join(a.out, 'last.pt'))
        if not val or m['cer'] < best:
            best = m.get('cer', best); torch.save(state, os.path.join(a.out, 'model.pt'))
        if step >= steps: break


if __name__ == '__main__':
    main()
