#!/usr/bin/env python3
"""Threshold calibration for margin suggestions, explanations, and a few 'beyond linking' demos.

  python3 -I scripts/calibrate.py [--student models/distilled/<name>]
"""
import argparse, os, sys
from collections import Counter, defaultdict
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Lexicon, content_toks, evaluate, load_eval, toks  # noqa
import methods as M  # noqa

ap = argparse.ArgumentParser()
ap.add_argument("--student", default="")
ap.add_argument("--noise", type=float, default=0.08)
a = ap.parse_args()

notes, grade, ltype, ff = load_eval(a.noise)
texts = [n["text"] for n in notes]
lex = Lexicon()
fz = M.Fuzzy([content_toks(t) for t in texts])
allf = [fz.normalise(toks(x)) for x in texts]
fixed = [[t for t in f if t not in M.STOP and not t.isdigit()] for f in allf]
ct = [M.concept_tokens(f, lex) for f in allf]
expd = [M.expand_text(x, lex, fz) for x in texts]
L = M.sim_tfidf([f + c for f, c in zip(fixed, ct)])
mats = {"lexicon tf-idf": L}
for e in ["potion8", "granite8"] + ([a.student] if a.student else []):
    emb = M.make_embedder(e)
    Se = M.sim_embed(emb, expd)[0]
    mats[f"hybrid lex+{os.path.basename(e)}"] = 0.5 * L + 0.5 * Se


def znorm(S):
    S = S.copy(); np.fill_diagonal(S, np.nan)
    mu = np.nanmean(S, 1, keepdims=True); sd = np.nanstd(S, 1, keepdims=True)
    Z = (S - mu) / sd
    Z = (Z + Z.T) / 2  # symmetric: a link must stand out for both pages
    np.fill_diagonal(Z, -9)
    return Z


n = len(notes)
linkable = [(grade[i] > 0).any() for i in range(n)]
print(f"{n} pages, {sum(linkable)} have at least one gold link, {n - sum(linkable)} have none\n")
print("| scoring | target precision | threshold | pages with a correct slip | slips shown per 100 pages | wrong slips per 100 pages | false-friend pairs shown |")
print("|---|---|---|---|---|---|---|")
for name, S0 in mats.items():
    for kind, S in (("raw cosine", S0.copy()), ("z-scored per page", znorm(S0))):
        np.fill_diagonal(S, -9)
        top = np.argsort(-S, 1)[:, :3]
        cand = sorted(((S[i, j], i, j) for i in range(n) for j in top[i]), reverse=True)
        for target in (0.8, 0.9, 0.95):
            best = None; tp = fp = 0; cov = set()
            for s, i, j in cand:
                if grade[i, j] > 0:
                    tp += 1; cov.add(i)
                else:
                    fp += 1
                if tp / (tp + fp) >= target:
                    best = (s, tp, fp, len(cov))
            if best is None:
                print(f"| {name}, {kind} | {target} | — | 0 | 0 | 0 | — |"); continue
            s, tp_, fp_, c = best
            shown = {(i, j) for sc, i, j in cand if sc >= s}
            ffs = sum(((x, y) in shown) or ((y, x) in shown) for x, y in ff)
            print(f"| {name}, {kind} | {target} | {s:.3f} | {c / sum(linkable):.0%} | {100 * (tp_ + fp_) / n:.0f} | {100 * fp_ / n:.1f} | {ffs}/{len(ff)} |")

# ---------------------------------------------------------------- explanations for a few suggested pairs
print("\nExplanations (shared concepts first, then shared rare words):")
best = mats.get(f"hybrid lex+granite8")
id2i = {x["id"]: i for i, x in enumerate(notes)}
df = Counter(t for f in fixed for t in set(f))
for qa in ["asc4", "hf4", "af3", "dka5", "bm3", "sep5", "tfs3", "mi1"]:
    i = id2i[qa]; S = best.copy(); np.fill_diagonal(S, -9); j = int(np.argmax(S[i]))
    ci = lex.surfaces(allf[i]); cj = lex.surfaces(allf[j])
    shared_c = [("/".join(sorted(ci[c])) if ci[c] == cj[c] else "/".join(sorted(ci[c])) + " ~ " + "/".join(sorted(cj[c]))) for c in ci if c in cj]
    shared_w = sorted(set(fixed[i]) & set(fixed[j]), key=lambda t: df[t])[:3]
    why = ("both mention: " + ", ".join(shared_c[:3])) if shared_c else ("shared words: " + ", ".join(shared_w) if shared_w else "similar wording (no shared terms)")
    print(f"  {qa:6s} -> {notes[j]['id']:6s} score {S[i, j]:.2f}  gold={'yes' if grade[i, j] else 'NO '}  {why}")

# ---------------------------------------------------------------- beyond linking: concept timeline, questions, near-duplicates
print("\nConcept timeline (pages per concept per quarter, top 8 concepts):")
by = defaultdict(Counter)
for k, x in enumerate(notes):
    got, _ = lex.concepts(allf[k])
    q = "Q" + str((int(x["date"][5:7]) - 1) // 3 + 1)
    for c in got:
        by[c][q] += 1
for c, cnt in sorted(by.items(), key=lambda kv: -sum(kv[1].values()))[:8]:
    print(f"  {lex.names[c]:40s} " + "  ".join(f"{q}:{cnt.get(q, 0)}" for q in ("Q1", "Q2", "Q3", "Q4")) + f"   total {sum(cnt.values())}")

print("\nOpen questions and their likely answers (question lines = '?' or 'Q:' or 'look up'):")
import re  # noqa
Sb = best.copy(); np.fill_diagonal(Sb, -9)
for k, x in enumerate(notes):
    qs = [l for l in x["text"].split("\n") if re.search(r"(^|\s)\?|\bQ:|look up|questions", l, re.I)]
    if not qs:
        continue
    later = [j for j in range(n) if notes[j]["date"] >= x["date"] and j != k]
    if not later:
        continue
    j = max(later, key=lambda j: Sb[k, j])
    print(f"  {x['id']:6s} '{qs[0].strip()[:60]}' -> {notes[j]['id']} ({notes[j]['date']}, score {Sb[k, j]:.2f}, gold={'yes' if grade[k, j] else 'no'})")
