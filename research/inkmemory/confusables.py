"""Look-alike words: hand-picked clinical pairs plus short lexicon words one edit apart."""
import os
from collections import defaultdict
from ink import lev, CHAR_ID

HERE = os.path.dirname(os.path.abspath(__file__))


def load(extra_words=(), path=os.path.join(HERE, 'lexicon', 'confusables.txt'),
         lexicon=os.path.join(HERE, 'lexicon', 'medical.txt')):
    pairs = defaultdict(set)
    for line in open(path):
        if line.strip() and not line.startswith('#'):
            a, b = line.split()[:2]; pairs[a].add(b); pairs[b].add(a)
    words = {w.strip() for w in open(lexicon) if w.strip()} | set(extra_words)
    short = sorted(w for w in words if 2 <= len(w) <= 5 and all(c in CHAR_ID for c in w))
    for i, a in enumerate(short):
        for b in short[i + 1:]:
            if abs(len(a) - len(b)) <= 1 and a.lower() != b.lower() and lev(a, b) == 1:
                pairs[a].add(b); pairs[b].add(a)
    return {k: sorted(v) for k, v in pairs.items()}
