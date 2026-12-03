#!/usr/bin/env python3
"""Run every linking method over the eval set and print a results table.

  python3 -I scripts/run_eval.py --noise 0.08                # main table
  python3 -I scripts/run_eval.py --noise 0.2 --only potion8,lex_full
  python3 -I scripts/run_eval.py --extra models/distilled/m2v_bge   # add a distilled static model dir
"""
import argparse, json, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADER, ROOT, Lexicon, evaluate, fmt_row, load_eval, toks, content_toks  # noqa
import methods as M  # noqa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--noise", type=float, default=0.08)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--only", default="")
    ap.add_argument("--extra", default="", help="comma list of model2vec dirs to add as static embedders")
    ap.add_argument("--json", default="")
    ap.add_argument("--raw", action="store_true", help="do not centre embeddings")
    ap.add_argument("--after", default="", help="score only queries dated after this (unseen by a student trained on earlier pages)")
    ap.add_argument("--lexdrop", type=float, default=0.0, help="drop this fraction of lexicon concepts (ablation)")
    a = ap.parse_args()
    notes, grade, ltype, ff = load_eval(a.noise, a.seed)
    texts = [n["text"] for n in notes]
    only = set(filter(None, a.only.split(",")))
    want = lambda k: not only or k in only  # noqa: E731
    drop = None
    if a.lexdrop:
        import random
        ids = [l.split("|")[0].strip() for l in open(os.path.join(ROOT, "data/lexicon.txt")) if l.strip() and not l.startswith("#")]
        drop = set(random.Random(a.seed).sample(ids, int(len(ids) * a.lexdrop)))
    lex = Lexicon(drop=drop)
    M.CENTER = not a.raw

    raw = [content_toks(t) for t in texts]
    fz = M.Fuzzy(raw)
    fixed = [[t for t in fz.normalise(toks(x)) if t not in M.STOP and not t.isdigit()] for x in texts]
    allfixed = [fz.normalise(toks(x)) for x in texts]
    ctoks = [M.concept_tokens(t, lex) for t in allfixed]
    expanded = [M.expand_text(x, lex, fz) for x in texts]

    results, mats = {}, {}

    def run(name, S):
        qm = np.array([n["date"] > a.after for n in notes]) if a.after else None
        r = evaluate(S, grade, ltype, ff, notes, qmask=qm)
        results[name] = r; mats[name] = S
        print(fmt_row(name, r), flush=True)

    print(f"noise={a.noise} notes={len(notes)} queries={(grade.sum(1) > 0).sum()} ff_pairs={len(ff)} lexdrop={a.lexdrop}\n")
    print(HEADER)
    if want("tfidf"):
        run("tfidf", M.sim_tfidf(raw))
    if want("bm25"):
        run("bm25", M.sim_bm25(raw))
    if want("tfidf_fuzzy"):
        run("tfidf_fuzzy", M.sim_tfidf(fixed))
    if want("concepts"):
        run("concepts_only", M.sim_tfidf(ctoks))
    if want("lex_full"):
        run("tfidf_fuzzy_lex", M.sim_tfidf([f + c for f, c in zip(fixed, ctoks)]))
    emb_names = ["potion8", "potion32", "scimd", "minilm", "minilm8", "bge8", "granite8"] + [e for e in a.extra.split(",") if e]
    embX = {}
    for e in emb_names:
        key = os.path.basename(e.rstrip("/")) if "/" in e else e
        if not (want(key) or want(key + "+exp") or want("hyb_" + key) or want(key + "+blocks")):
            continue
        t0 = time.time()
        emb = M.make_embedder(e)
        S, X = M.sim_embed(emb, texts)
        if want(key):
            run(key, S)
        if want(key + "+exp"):
            run(key + "+exp", M.sim_embed(emb, expanded)[0])
        embX[key] = (emb, X, S)
        if want("hyb_" + key):
            L = mats.get("tfidf_fuzzy_lex")
            if L is None:
                L = M.sim_tfidf([f + c for f, c in zip(fixed, ctoks)])
            Se = M.sim_embed(emb, expanded)[0]
            for al in (0.5,):
                run(f"hyb_{key}+exp+lex a={al}", al * L + (1 - al) * Se)
        if want(key + "+blocks"):
            Se, Xe = M.sim_embed(emb, expanded)
            B = M.sim_blocks(emb, expanded, Xe)
            run(key + "+exp+blocks", np.maximum(Se, 0.9 * B))
        print(f"   ({key}: {time.time() - t0:.1f}s)", file=sys.stderr)
    if a.json:
        os.makedirs(os.path.dirname(a.json), exist_ok=True)
        json.dump({k: {kk: vv for kk, vv in v.items()} for k, v in results.items()}, open(a.json, "w"), indent=1, default=str)
    return results, mats, notes, grade


if __name__ == "__main__":
    main()
