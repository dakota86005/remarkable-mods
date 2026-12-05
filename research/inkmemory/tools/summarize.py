"""Turn round reports into one Markdown table (numbers only, safe to paste anywhere).
  python tools/summarize.py runs/r2_hist runs/r2_cb runs/r2_forger --baseline data/old_baseline.json --out runs/round2-summary.md"""
import argparse, json, os


def pct(x): return f"{100 * x:.1f}%" if isinstance(x, (int, float)) else '-'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+'); ap.add_argument('--baseline'); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    L = ['# Ink memory, round 2', '', 'Test = newest 20% of your real-note pages (never trained on). Words exactly right / character error.', '',
         '| model | letters only | + memory | + memory + phrases | BRUSH val |', '|---|---|---|---|---|']
    if a.baseline and os.path.exists(a.baseline):
        b = json.load(open(a.baseline))
        L.append(f"| old model (round 1) | {pct(b.get('word_acc'))} / {pct(b.get('cer'))} | - | - | - |")
    reps = {}
    for r in a.runs:
        p = os.path.join(r, 'report.json')
        if not os.path.exists(p): continue
        rep = reps[r] = json.load(open(p))
        log = [json.loads(l) for l in open(os.path.join(r, 'log.jsonl'))] if os.path.exists(os.path.join(r, 'log.jsonl')) else []
        bv = min((x for x in log if 'val_cer' in x), key=lambda x: x['val_cer'], default={})
        cell = lambda k: f"{pct(rep[k]['all']['word_acc'])} / {pct(rep[k]['all']['cer'])}"
        L.append(f"| {os.path.basename(r)} | {cell('letters_only')} | {cell('memory')} | {cell('memory_phrases')} | "
                 f"{pct(bv.get('val_word_acc'))} / {pct(bv.get('val_cer'))} |")
    for r, rep in reps.items():
        L += ['', f'## {os.path.basename(r)}', '', '| written before | n | letters | memory + phrases |', '|---|---|---|---|']
        for bkt in ('never', 'once', '2-4x', '5x+'):
            if bkt in rep['letters_only']:
                L.append(f"| {bkt} | {rep['letters_only'][bkt]['n']} | {pct(rep['letters_only'][bkt]['word_acc'])} | "
                         f"{pct(rep['memory_phrases'].get(bkt, {}).get('word_acc'))} |")
        u = rep['unsure']
        L += ['', f"Unsure flag: {pct(u['flagged'])} of words flagged, {pct(u['flagged_were_wrong'])} of flagged were wrong; "
              f"confident words {pct(u['confident']['word_acc'])} right; silent look-alike errors {u['silent_lookalike_errors']} "
              f"of {u['lookalike_words']} look-alike words.",
              f"Weights: {rep['memory_phrases']['weights']}",
              'Memory curve (words right): ' + ', '.join(f"{int(c['memory_fraction'] * 100)}% → {pct(c['all']['word_acc'])}" for c in rep['memory_curve'])]
    open(a.out, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
