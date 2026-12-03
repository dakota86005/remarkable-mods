"""Does requiring an explanation (a shared concept, or >=2 shared rare words) raise slip precision?"""
import os, sys
from collections import Counter
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import methods as M
notes, grade, lt, ff = load_eval(0.08)
texts = [n['text'] for n in notes]; lex = Lexicon(); fz = M.Fuzzy([content_toks(t) for t in texts])
allf = [fz.normalise(toks(x)) for x in texts]; fixed = [[t for t in f if t not in M.STOP and not t.isdigit()] for f in allf]
ct = [M.concept_tokens(f, lex) for f in allf]; L = M.sim_tfidf([f + c for f, c in zip(fixed, ct)])
expd = [M.expand_text(x, lex, fz) for x in texts]
df = Counter(t for f in fixed for t in set(f)); n = len(notes)
cons = [set(lex.concepts(f)[0]) for f in allf]
def explained(i, j):
    if cons[i] & cons[j]:
        return True
    rare = [t for t in set(fixed[i]) & set(fixed[j]) if df[t] <= max(2, 0.03 * n) and len(t) >= 3]
    return len(rare) >= 2
for e in ['potion8', 'granite8']:
    S = 0.5 * L + 0.5 * M.sim_embed(M.make_embedder(e), expd)[0]; np.fill_diagonal(S, -9)
    rows = []
    for i in range(n):
        j = int(np.argmax(S[i])); rows.append((S[i, j], grade[i, j] > 0, explained(i, j)))
    rows.sort(reverse=True)
    for k in (30, 60, 90):
        top = rows[:k]
        ex = [r for r in top if r[2]]
        print(f"hybrid lex+{e}: top-{k} page-level slips  precision {np.mean([r[1] for r in top]):.2f} | keep only explained: {len(ex)} slips, precision {np.mean([r[1] for r in ex]):.2f}")
    allx = [r for r in rows if r[2]]; noex = [r for r in rows if not r[2]]
    print(f"   all top-1: explained {len(allx)} prec {np.mean([r[1] for r in allx]):.2f}; unexplained {len(noex)} prec {np.mean([r[1] for r in noex]):.2f}")
