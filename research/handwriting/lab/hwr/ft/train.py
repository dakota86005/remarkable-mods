"""Fine-tune armrest's english_ascii model on word-level (ink -> cloud text) pairs from the collected library.
Test = HWR Lab (pre-edit snapshot), never trained on. Validation = ~15% of other pages, split by page.
Prints aggregate numbers only (no note text) for the real library."""
import os, sys, json, time, random, glob, sqlite3, math, resource
import numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prep import *
from model import ArmrestNet, load_from_tflite, export_to_tflite
torch.set_num_threads(8); random.seed(0); np.random.seed(0); torch.manual_seed(0)
R = os.path.expanduser('~/Developer/hwr-research'); OUT = os.path.join(R, 'armrest/ft/out'); os.makedirs(OUT, exist_ok=True)
LAB = 'f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f'
EPOCHS = int(os.environ.get('EPOCHS', 30)); LR = float(os.environ.get('LR', 1e-4)); BS = 32; PATIENCE = int(os.environ.get('PATIENCE', 6))

def items_from(db, roots, entry_filter):
    con = sqlite3.connect(f'file:{db}?mode=ro&immutable=1', uri=True); items = []; skipped = {}
    for e, pid, text, ws in con.execute("select entryId,pageId,handwrittenText,wordStrokes from search where type=1"):
        if not entry_filter(e): continue
        rm = next((c for d in roots for c in glob.glob(os.path.join(d, '**', e, pid + '.rm'), recursive=True)), None)
        if not rm: skipped['no_rm'] = skipped.get('no_rm', 0) + 1; continue
        pts, anchored = load_points(rm)
        if anchored: skipped['anchored_page'] = skipped.get('anchored_page', 0) + 1; continue
        k = calib_k(pts.values())
        for w, ids in zip((text or '').split(), parse_word_strokes(ws or '')):
            if not ids or any(s not in pts for s in ids): skipped['missing_ids'] = skipped.get('missing_ids', 0) + 1; continue
            if any(ch not in CHARS for ch in w) or '#' in w: skipped['alphabet'] = skipped.get('alphabet', 0) + 1; continue
            strokes = [[(p.x, p.y, p.speed) for p in pts[s]] for s in sorted(set(ids), key=lambda s: s[1])]
            items.append({"doc": e, "page": pid, "text": w, "strokes": strokes, "k": k})
    return items, skipped

class P:  # light point shim so build_ink works on stored tuples
    __slots__ = ('x', 'y', 'speed')
    def __init__(self, t): self.x, self.y, self.speed = t
def make_input(it, aug=False):
    kk = it['k'] * (random.uniform(0.7, 1.4) if aug else 1.0)
    ink = build_ink([[P(t) for t in s] for s in it['strokes']], kk)
    if aug:
        j = 0.1; sx, sh, sy = random.uniform(1 - j, 1 + j), random.uniform(-2 * j, 2 * j), random.uniform(1 - j, 1 + j)
        ink = [[(x * sx + y * sh + random.gauss(0, 0.3), y * sy + random.gauss(0, 0.3), t) for x, y, t in s] for s in ink]
    buf, n, total = encode(ink)
    return buf, n, total

def evaluate(model, items):
    model.eval(); E = N = exact = 0; preds = []
    with torch.no_grad():
        for b in range(0, len(items), BS):
            batch = items[b:b + BS]; enc = [make_input(i) for i in batch]
            x = torch.from_numpy(np.stack([e[0] for e in enc])); out = model(x).exp().numpy()
            for i, e, o in zip(batch, enc, out):
                g = greedy(o[:e[1]]); preds.append(g); E += lev(i['text'], g); N += len(i['text']); exact += g == i['text']
    return E / max(1, N), exact, preds

if __name__ == '__main__':
    t0 = time.time()
    lib, sk = items_from(os.path.join(R, 'rm-search-index.db'), [os.path.join(R, 'docs'), os.path.join(R, 'allrm')], lambda e: e != LAB)
    test, skt = items_from(os.path.join(R, 'lab/snap/db-pre-edit.db'), [os.path.join(R, 'lab/snap/doc-pre-edit')], lambda e: e == LAB)
    pages = sorted({i['page'] for i in lib}); random.shuffle(pages); nval = max(1, round(.15 * len(pages)))
    valp = set(pages[:nval]); train = [i for i in lib if i['page'] not in valp]; val = [i for i in lib if i['page'] in valp]
    train = [i for i in train if make_input(i)[2] <= 512]
    print(json.dumps({"library_words_usable": len(lib), "skipped": sk, "pages_total": len(pages), "train_words": len(train), "val_words": len(val), "val_pages": nval, "test_words": len(test), "test_skipped": skt}), flush=True)
    model = load_from_tflite(ArmrestNet(dropout=float(os.environ.get('DROPOUT', 0.1))), os.path.join(R, 'armrest/english_ascii.tflite'))
    base_val, base_val_exact, _ = evaluate(model, val); base_test, base_test_exact, base_preds = evaluate(model, test)
    print(json.dumps({"epoch": 0, "val_cer": round(base_val, 3), "val_exact": base_val_exact, "test_cer": round(base_test, 3), "test_exact": base_test_exact}), flush=True)
    opt = torch.optim.Adam(model.parameters(), lr=LR); ctc = torch.nn.CTCLoss(blank=BLANK, zero_infinity=True)
    best = (base_val, 0); torch.save(model.state_dict(), os.path.join(OUT, 'best.pt')); bad = 0; curve = []
    for ep in range(1, EPOCHS + 1):
        model.train(); random.shuffle(train); tl = 0; nb = 0
        for b in range(0, len(train), BS):
            batch = train[b:b + BS]; enc = [make_input(i, aug=True) for i in batch]
            x = torch.from_numpy(np.stack([e[0] for e in enc])); lp = model(x).transpose(0, 1)    # [T, B, C]
            tgt = torch.tensor([CHARS.index(ch) for i in batch for ch in i['text']])
            loss = ctc(lp, tgt, torch.tensor([e[1] for e in enc]), torch.tensor([len(i['text']) for i in batch]))
            opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
            tl += float(loss); nb += 1
        vc, ve, _ = evaluate(model, val); curve.append(round(vc, 3))
        print(json.dumps({"epoch": ep, "train_loss": round(tl / nb, 3), "val_cer": round(vc, 3), "val_exact": ve, "min": round((time.time() - t0) / 60, 1)}), flush=True)
        if vc < best[0] - 1e-4: best = (vc, ep); bad = 0; torch.save(model.state_dict(), os.path.join(OUT, 'best.pt'))
        else:
            bad += 1
            if bad >= PATIENCE: break
    model.load_state_dict(torch.load(os.path.join(OUT, 'best.pt')))
    tc, te, tpreds = evaluate(model, test)
    n = export_to_tflite(model, os.path.join(R, 'armrest/english_ascii.tflite'), os.path.join(OUT, 'english_ascii_ft.tflite'))
    res = {"best_epoch": best[1], "val_cer_before": round(base_val, 3), "val_cer_after": round(best[0], 3), "val_curve": curve,
           "test_cer_before": round(base_test, 3), "test_cer_after": round(tc, 3), "test_exact_before": base_test_exact, "test_exact_after": te, "test_words": len(test),
           "train_minutes": round((time.time() - t0) / 60, 1), "tensors_exported": n, "tflite_bytes": os.path.getsize(os.path.join(OUT, 'english_ascii_ft.tflite')),
           "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6)}
    # per-word test list (HWR Lab is disposable test content)
    res["test_words_list"] = [(i['page'][:8], i['text'], b, a) for i, b, a in zip(test, base_preds, tpreds)]
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != 'test_words_list'}), flush=True)
