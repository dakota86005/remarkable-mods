#!/usr/bin/env python3
"""E14 scorer: compare linking methods on the probe set Dakota wrote by hand.

  python3 -I score.py <copy of rm-search-index.db> [--doc <entryId>] [--lexicon <lexicon.txt>] [--noise-free] [--show]

Reads a COPY of the native index (opened read-only). Finds the notebook holding the numbered jottings (the
document with the most "12." style markers, or --doc), splits each page's recognised text at the markers
(keeping, on each page, the longest run of increasing numbers, so a number inside a jotting is ignored),
and maps each jotting to its prompt in topics.lists(). The gold links follow from the numbers: the two
jottings of a topic belong together, and the two sides of a false friend must not be linked.

Prints counts and metrics only. --show also prints each parsed jotting (for Dakota's own screen; never
paste it into a commit).
"""
import argparse, os, re, sqlite3, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import topics  # noqa: E402
from common import Lexicon, evaluate, toks, content_toks  # noqa: E402
import methods as M  # noqa: E402

MARK = re.compile(r"(?<![\w.,])(\d{1,2})\s?[.):](?!\d)")


def pages_of(db):
    """[(entryId, pageId, text)] for page rows."""
    try:
        rows = db.execute("SELECT entryId, pageId, handwrittenText FROM search WHERE type=1 OR type='1'").fetchall()
    except sqlite3.OperationalError:   # no FTS5 in this Python: read the content table directly
        rows = db.execute("SELECT c0, c1, c2 FROM search_content WHERE c8=1 OR c8='1'").fetchall()
    return [(e, p, t or "") for e, p, t in rows]


def lis(marks):
    """Longest strictly increasing run of marker values, in reading order: [(pos, end, value)]."""
    best, prev = [1] * len(marks), [-1] * len(marks)
    for i in range(len(marks)):
        for j in range(i):
            if marks[j][2] < marks[i][2] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    if not marks:
        return []
    i = max(range(len(marks)), key=lambda k: best[k]); out = []
    while i >= 0:
        out.append(marks[i]); i = prev[i]
    return out[::-1]


def split(text, nmax):
    marks = [(m.start(), m.end(), int(m.group(1))) for m in MARK.finditer(text) if 1 <= int(m.group(1)) <= nmax]
    keep = lis(marks); out = {}
    for k, (s, e, v) in enumerate(keep):
        end = keep[k + 1][0] if k + 1 < len(keep) else len(text)
        out[v] = text[e:end].strip()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("index")
    ap.add_argument("--doc", default="")
    ap.add_argument("--lexicon", default=os.path.join(HERE, "..", "data", "lexicon.txt"))
    ap.add_argument("--models", default="", help="the linking models folder (spelling dictionaries), if not ../models")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    L = topics.lists(); nmax = len(L)
    db = sqlite3.connect(f"file:{os.path.abspath(a.index)}?mode=ro", uri=True)
    pages = pages_of(db)
    if a.doc:
        doc = a.doc
    else:   # the document with the most markers
        score = {}
        for e, p, t in pages:
            score[e] = score.get(e, 0) + len(split(t, nmax))
        doc = max(score, key=score.get) if score else ""
    items, dup = {}, 0
    for e, p, t in pages:
        if e != doc:
            continue
        for v, txt in split(t, nmax).items():
            if v in items:
                dup += 1
                if len(txt) <= len(items[v]):
                    continue
            items[v] = txt
    have = [n for n in range(1, nmax + 1) if items.get(n)]
    print(f"notebook {doc[:8]}…: {sum(1 for x in pages if x[0] == doc)} pages, {len(have)} of {nmax} jottings found"
          + (f", {dup} numbers seen twice" if dup else "") + (f"; missing {[n for n in range(1, nmax + 1) if n not in items][:12]}" if len(have) < nmax else ""))
    if a.show:
        for n in have:
            print(f"  {n:2d} [{L[n - 1][1]}] {items[n]}")
    # the notes in number order, with the gold structure from the prompts
    notes = [dict(id=n, cluster=L[n - 1][1], text=items[n], clean=items[n]) for n in have]
    idx = {x["id"]: i for i, x in enumerate(notes)}
    same, ff = topics.gold([(n, L[n - 1][1], L[n - 1][2]) for n in have])
    N = len(notes); grade = np.zeros((N, N), np.int8); ltype = {}
    for x, y in same:
        i, j = idx[x], idx[y]; grade[i, j] = grade[j, i] = 2; ltype[(i, j)] = ltype[(j, i)] = "topic"
    ffp = [(idx[x], idx[y]) for x, y in ff]
    low = sum(1 for x, y in same if len(set(content_toks(items[x])) & set(content_toks(items[y]))) <= 1)
    print(f"{len(same)} topic pairs ({low} of them share at most one word), {len(ffp)} false-friend pairs\n")
    texts = [x["text"] for x in notes]
    lex = Lexicon(path=a.lexicon)
    raw = [content_toks(t) for t in texts]
    if a.models:
        M.MODELS = a.models; M.OLD_MODELS = a.models
    try:        # the spelling step needs dictionaries that are not committed (GPL / model vocabularies)
        fz = M.Fuzzy(raw); norm = fz.normalise
    except (OSError, ImportError) as e:
        fz = None; norm = lambda t: t  # noqa: E731
        print(f"(no spelling step: {type(e).__name__}; pass --models to add it)\n")
    fixed = [[t for t in norm(toks(x)) if t not in M.STOP and not t.isdigit()] for x in texts]
    ctoks = [M.concept_tokens(norm(toks(x)), lex) for x in texts]
    runs = [("TF-IDF", M.sim_tfidf(raw))] + ([("TF-IDF + spelling", M.sim_tfidf(fixed))] if fz else []) + \
           [("concepts only", M.sim_tfidf(ctoks)), ("TF-IDF" + (" + spelling" if fz else "") + " + lexicon", M.sim_tfidf([f + c for f, c in zip(fixed, ctoks)]))]
    print("| method | P@1 | R@5 | MRR | hit@5, pairs sharing ≤1 word | false friend in top 3 ↓ | coverage at precision .9 |\n|---|---|---|---|---|---|---|")
    for name, S in runs:
        r = evaluate(S, grade, ltype, ffp, notes)
        lo = r.get("hit@5_by_overlap", {}).get("shares<=1 word", (float("nan"), 0))[0]
        print(f"| {name} | {r['P@1']:.2f} | {r['R@5']:.2f} | {r['MRR']:.2f} | {lo:.2f} | {r['FF@3']:.2f} | {r['coverage@prec'][0.9]:.2f} |")
    lexhit = sum(1 for c in ctoks if c)
    print(f"\nlexicon: {lexhit} of {N} jottings name at least one concept it knows")


if __name__ == "__main__":
    main()
