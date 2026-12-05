"""Write the 'history' part of your words (oldest 70% of pages) for fine-tuning, so the
model never trains on the tune/test pages that evaluate.py scores.
  python tools/split_history.py data/mine.jsonl  ->  data/mine_history.jsonl"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from evaluate import split_by_page
from ink import read_jsonl

src = sys.argv[1]
hist, tune, test = split_by_page(list(read_jsonl(src)))
out = src.replace('.jsonl', '_history.jsonl')
with open(out, 'w') as f:
    for r in hist: f.write(json.dumps(r) + '\n')
print(f'{len(hist)} history words -> {out} (held out: {len(tune)} tune, {len(test)} test)')
