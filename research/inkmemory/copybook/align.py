"""Give copybook words their exact text. reMarkable's recogniser groups your strokes into
words (wordStrokes) and reads them, sometimes wrongly; we know what you were copying, so we
align its reading to the prompt words page by page and keep the prompt word as the label.

  python export_rm.py ... --only-doc <copybook doc id> --out data/copybook_raw.jsonl
  python copybook/align.py copybook/prompts.txt data/copybook_raw.jsonl data/copybook.jsonl

A recognised word is relabelled only when it lines up with a prompt word closely enough
(similarity >= --min_sim, similar length); merged or split words are dropped rather than guessed.
Prints counts only."""
import argparse, json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ink import lev, read_jsonl
from make_pdf import pages_of


def sim(a, b):
    a, b = a.lower(), b.lower()
    return 1 - lev(a, b) / max(len(a), len(b), 1)


def align(rec, ref, gap=0.6):
    """Needleman-Wunsch over words. Returns [(i_rec, j_ref)] matched pairs."""
    n, m = len(rec), len(ref)
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    B = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1): D[i][0], B[i][0] = i * gap, 'u'
    for j in range(1, m + 1): D[0][j], B[0][j] = j * gap, 'l'
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            opts = [(D[i - 1][j - 1] + 1 - sim(rec[i - 1], ref[j - 1]), 'd'),
                    (D[i - 1][j] + gap, 'u'), (D[i][j - 1] + gap, 'l')]
            D[i][j], B[i][j] = min(opts)
    i, j, out = n, m, []
    while i or j:
        b = B[i][j]
        if b == 'd': out.append((i - 1, j - 1)); i -= 1; j -= 1
        elif b == 'u': i -= 1
        else: j -= 1
    return out[::-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('prompts'); ap.add_argument('raw'); ap.add_argument('out')
    ap.add_argument('--min_sim', type=float, default=0.6)
    a = ap.parse_args()
    pages = [' '.join(lines).split() for _, lines in pages_of(a.prompts)]
    by_page = defaultdict(list)
    for r in read_jsonl(a.raw):
        by_page[r['order'] % 1000].append(r)  # export_rm: order = time*1000 + page index
    kept = changed = dropped = 0
    with open(a.out, 'w') as f:
        for idx, rows in sorted(by_page.items()):
            if idx >= len(pages): dropped += len(rows); continue
            rows.sort(key=lambda r: r['word'])
            ref = pages[idx]
            pairs = align([r['text'] for r in rows], ref)
            dropped += len(rows) - len(pairs)
            for i, j in pairs:
                r = rows[i]
                lr, lp = len(r['text']), len(ref[j])
                if sim(r['text'], ref[j]) < a.min_sim or abs(lr - lp) > max(2, 0.4 * lp):
                    dropped += 1; continue  # likely merged/split words: don't guess
                changed += r['text'] != ref[j]
                f.write(json.dumps({**r, 'text': ref[j], 'src': 'copybook', 'recognised': r['text']}) + '\n')
                kept += 1
    print(f'{kept} labelled words ({changed} corrected from the recogniser), {dropped} dropped')


if __name__ == '__main__':
    main()
