"""Does memory help, and does it grow? A chronological test on your own pages.

Pages are ordered by when they were written. The oldest 70% are "history" (memory, and
fine-tuning data), the next 10% tune the reader's weights, the newest 20% are the test.
Reports letters-only vs ink memory, and accuracy as the memory grows (0/25/50/100%).

  python evaluate.py --model runs/mine/model.pt --words data/mine.jsonl \
      --lexicon lexicon/medical.txt data/common-en.txt --out runs/mine/report.json
"""
import argparse, json, random
from collections import OrderedDict
import torch
from model import InkMemoryModel
from memory import InkMemory
from ink import read_jsonl, lev


def split_by_page(rows, hist=0.7, tune=0.1):
    pages = list(OrderedDict.fromkeys(r['page'] for r in sorted(rows, key=lambda r: r['order'])))
    a, b = int(len(pages) * hist), int(len(pages) * (hist + tune))
    sets = [set(pages[:a]), set(pages[a:b]), set(pages[b:])]
    return [[r for r in rows if r['page'] in s] for s in sets]


def metrics(preds, rows, seen=None):
    out = {}
    groups = {'all': range(len(rows))}
    if seen is not None:
        groups['seen_before'] = [i for i, r in enumerate(rows) if r['text'] in seen]
        groups['new_words'] = [i for i, r in enumerate(rows) if r['text'] not in seen]
    for g, idx in groups.items():
        idx = list(idx)
        if not idx: continue
        ed = sum(lev(preds[i], rows[i]['text']) for i in idx)
        n = sum(len(rows[i]['text']) for i in idx)
        out[g] = {'n': len(idx), 'cer': round(ed / max(n, 1), 4),
                  'word_acc': round(sum(preds[i] == rows[i]['text'] for i in idx) / len(idx), 4)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--words', required=True)
    ap.add_argument('--lexicon', nargs='*', default=[])
    ap.add_argument('--out')
    a = ap.parse_args()
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = InkMemoryModel().to(dev)
    model.load_state_dict(torch.load(a.model, map_location=dev)['model'])
    rows = list(read_jsonl(a.words))
    hist, tune, test = split_by_page(rows)
    lex = [w.strip() for f in a.lexicon for w in open(f) if w.strip() and not w.startswith('#')]
    print(f'history {len(hist)} words, tune {len(tune)}, test {len(test)}, lexicon {len(lex)}')

    mem = InkMemory(model, dev, lex)
    report = {'sizes': {'history': len(hist), 'tune': len(tune), 'test': len(test), 'lexicon': len(lex)}}
    # letters only = the plain baseline any recognizer would have
    letters = [max(c.items(), key=lambda kv: kv[1]['src'] == 'letters')[0] for c in mem.candidates(test)]
    report['letters_only'] = metrics(letters, test, {r['text'] for r in hist})
    curve = []
    rng = random.Random(0)
    for frac in (0.0, 0.25, 0.5, 1.0):
        m = InkMemory(model, dev, lex)
        m.add(hist[:int(len(hist) * frac)])  # oldest first: memory as it was at that time
        w, tacc = m.tune(tune) if tune else (m.w, None)
        preds = [s[1] for s in m.read(test)]
        res = metrics(preds, test, set(m.texts))
        curve.append({'memory_fraction': frac, 'memory_words': len(m.texts), 'weights': w, **res})
        print(f"memory {frac:>4.0%} ({len(m.texts)} words): {res['all']}", flush=True)
    report['memory_curve'] = curve
    print('letters only:', report['letters_only']['all'])
    if a.out:
        json.dump(report, open(a.out, 'w'), indent=2)


if __name__ == '__main__':
    main()
