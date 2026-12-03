"""Show top-3 for each query under one method (default: lexicon TF-IDF + granite hybrid) to inspect errors."""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import methods as M
notes, grade, lt, ff = load_eval(0.08)
texts = [n['text'] for n in notes]; lex = Lexicon()
raw = [content_toks(t) for t in texts]; fz = M.Fuzzy(raw)
allf = [fz.normalise(toks(x)) for x in texts]
fixed = [[t for t in a if t not in M.STOP and not t.isdigit()] for a in allf]
ct = [M.concept_tokens(t, lex) for t in allf]
L = M.sim_tfidf([f + c for f, c in zip(fixed, ct)])
which = sys.argv[1] if len(sys.argv) > 1 else 'granite8'
emb = M.make_embedder(which)
Se = M.sim_embed(emb, [M.expand_text(x, lex, fz) for x in texts])[0]
S = 0.5 * L + 0.5 * Se; np.fill_diagonal(S, -9)
for i, n in enumerate(notes):
    o = np.argsort(-S[i])[:3]
    marks = ''.join('+' if grade[i, j] else '-' for j in o)
    if marks[0] == '-' or n['cluster'].startswith(('ff_', 'solo_')):
        print(f"{n['id']:9s} {marks}  " + "  ".join(f"{notes[j]['id']}({S[i,j]:.2f})" for j in o))
