"""Does memory help, does it grow, and does the reader know when it's unsure?

Pages are ordered by when they were written. The oldest 80% are history (memory, and
fine-tuning data); the newest 20% are the test. Reader weights are fitted
leave-one-page-out on the history alone, so nothing about the test leaks in.

Reports, on the test words:
  * letters only (the plain reader), memory without the phrase model, memory + phrase model
  * accuracy as memory grows (0/25/50/100% of history, oldest first)
  * by how often the word appears in memory (never, once, 2-4x, 5x+)
  * unsure flags: accuracy on confident words, how many get flagged, and silent look-alike
    errors (a bid/tid-style word read wrong without a flag)

  python evaluate.py --model runs/mine/model.pt --words data/mine.jsonl \
      --lexicon lexicon/medical.txt --out runs/mine/report.json
Copybook ink is never in the test: pass only real notes as --words.
"""
import argparse, json
from collections import OrderedDict, Counter
import torch
from model import InkMemoryModel
from memory import InkMemory
from ink import read_jsonl, lev, pick_device
import confusables


def split_by_page(rows, hist=0.8, tune=0.0):
    pages = list(OrderedDict.fromkeys(r['page'] for r in sorted(rows, key=lambda r: r['order'])))
    a, b = int(len(pages) * hist), int(len(pages) * (hist + tune))
    sets = [set(pages[:a]), set(pages[a:b]), set(pages[b:])]
    return [[r for r in rows if r['page'] in s] for s in sets]


def score(preds, rows):
    ed = sum(lev(p, r['text']) for p, r in zip(preds, rows))
    n = sum(len(r['text']) for r in rows)
    return {'n': len(rows), 'cer': round(ed / max(n, 1), 4),
            'word_acc': round(sum(p == r['text'] for p, r in zip(preds, rows)) / max(len(rows), 1), 4)}


def breakdown(preds, rows, mem_counts):
    out = {'all': score(preds, rows)}
    buckets = {'never': lambda c: c == 0, 'once': lambda c: c == 1, '2-4x': lambda c: 2 <= c <= 4, '5x+': lambda c: c >= 5}
    for name, f in buckets.items():
        idx = [i for i, r in enumerate(rows) if f(mem_counts[r['text']])]
        if idx: out[name] = score([preds[i] for i in idx], [rows[i] for i in idx])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--words', required=True)
    ap.add_argument('--lexicon', nargs='*', default=[])
    ap.add_argument('--out')
    a = ap.parse_args()
    dev = pick_device()
    model = InkMemoryModel().to(dev)
    model.load_state_dict(torch.load(a.model, map_location=dev)['model'])
    rows = list(read_jsonl(a.words))
    hist, _, test = split_by_page(rows)
    lex = [w.strip() for f in a.lexicon for w in open(f) if w.strip() and not w.startswith('#')]
    conf = confusables.load([r['text'] for r in hist])
    print(f'history {len(hist)} words, test {len(test)}, lexicon {len(lex)}')
    report = {'sizes': {'history': len(hist), 'test': len(test), 'lexicon': len(lex)}}

    full = InkMemory(model, dev, lex, conf); full.add(hist)
    counts = Counter(full.texts)
    cands = full.candidates(test)
    letters = [next(t for t, v in c.items() if v['src'] == 'letters') for c in cands]
    report['letters_only'] = breakdown(letters, test, counts)

    w_nolm, acc_nolm = full.tune(lm_grid=(0,))
    nolm = [t for t, _, _ in full.decode(test, cands, w_nolm)]
    report['memory'] = {'weights': w_nolm, 'lopo_history_acc': acc_nolm, **breakdown(nolm, test, counts)}

    w, acc = full.tune()
    res = full.decode(test, cands, w)
    preds = [t for t, _, _ in res]
    report['memory_phrases'] = {'weights': w, 'lopo_history_acc': acc, **breakdown(preds, test, counts)}

    flags = [m < full.unsure for _, m, _ in res]
    conf_idx = [i for i, f in enumerate(flags) if not f]
    look = [i for i, r in enumerate(test) if r['text'] in conf]
    report['unsure'] = {
        'margin_threshold': full.unsure,
        'flagged': round(sum(flags) / max(len(flags), 1), 4),
        'confident': score([preds[i] for i in conf_idx], [test[i] for i in conf_idx]),
        'flagged_were_wrong': round(sum(preds[i] != test[i]['text'] for i, f in enumerate(flags) if f) / max(sum(flags), 1), 4),
        'lookalike_words': len(look),
        'silent_lookalike_errors': sum(preds[i] != test[i]['text'] and not flags[i] for i in look),
    }

    curve = []
    for frac in (0.0, 0.25, 0.5, 1.0):
        m = InkMemory(model, dev, lex, conf)
        m.add(hist[:int(len(hist) * frac)])  # memory as it was at that time
        if m.rows: m.tune()
        else: m.w = {'mem': 0, 'txt': 1.0, 'ctc': 1.0, 'lm': 0}
        p = [t for t, _, _ in m.decode(test, m.candidates(test))]
        res_f = breakdown(p, test, Counter(m.texts))
        curve.append({'memory_fraction': frac, 'memory_words': len(m.texts), 'weights': m.w, **res_f})
        print(f"memory {frac:>4.0%} ({len(m.texts)} words): {res_f['all']}", flush=True)
    report['memory_curve'] = curve
    for k in ('letters_only', 'memory', 'memory_phrases'):
        print(f"{k:15s} {report[k]['all']}")
    print('unsure', report['unsure'])
    if a.out:
        json.dump(report, open(a.out, 'w'), indent=2)


if __name__ == '__main__':
    main()
