"""Shared pieces: eval-set loading, HWR noise, tokenising, lexicon, metrics."""
import gzip, json, math, os, random, re, sys
from collections import Counter, defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
MODELS = os.path.join(ROOT, "models")
OLD_MODELS = os.path.join(os.path.dirname(ROOT), "models")
sys.path.insert(0, HERE)
import evalset  # noqa: E402

# ------------------------------------------------------------------ HWR noise (same confusion table as bench/gen_corpus.py)
CONFUSIONS = [("rn", "m"), ("m", "rn"), ("cl", "d"), ("d", "cl"), ("l", "1"), ("1", "l"), ("o", "0"), ("0", "o"),
              ("a", "o"), ("o", "a"), ("e", "c"), ("c", "e"), ("u", "v"), ("v", "u"), ("n", "h"), ("h", "n"),
              ("i", "l"), ("t", "f"), ("g", "q"), ("s", "5"), ("I", "l"), ("w", "vv"), ("ii", "u"), ("B", "13"),
              ("%", "1"), ("%", "l")]


def hwr_word(w, rng, rate):
    if len(w) < 2 or rng.random() > rate:
        return w
    r = rng.random()
    if r < 0.55:
        c = [(a, b) for a, b in CONFUSIONS if a in w]
        if c:
            a, b = rng.choice(c)
            ks = [k for k in range(len(w)) if w.startswith(a, k)]
            k = rng.choice(ks)
            return w[:k] + b + w[k + len(a):]
    if r < 0.75:
        k = rng.randrange(len(w)); return w[:k] + w[k + 1:]
    if r < 0.85:
        k = rng.randrange(len(w)); return w[:k] + w[k] + w[k:]
    if r < 0.93:
        return w[0].swapcase() + w[1:]
    return w + rng.choice([".", ",", "'", "-"])


def hwr_text(text, rng, rate):
    """Per-word confusions, occasional merged neighbours, and a word broken across a line (borin / g)."""
    out_lines = []
    for line in text.split("\n"):
        ws = [hwr_word(w, rng, rate) for w in line.split()]
        merged, j = [], 0
        while j < len(ws):
            if j + 1 < len(ws) and rng.random() < rate * 0.15:
                merged.append(ws[j] + ws[j + 1]); j += 2
            else:
                merged.append(ws[j]); j += 1
        out_lines.append(" ".join(merged))
    # rare: break a long word across lines
    if rng.random() < rate:
        li = rng.randrange(len(out_lines)); ws = out_lines[li].split()
        long = [k for k, w in enumerate(ws) if len(w) >= 7]
        if long:
            k = rng.choice(long); w = ws[k]; cut = rng.randrange(3, len(w) - 1)
            out_lines[li] = " ".join(ws[:k] + [w[:cut]]); out_lines.insert(li + 1, " ".join([w[cut:]] + ws[k + 1:]))
    return "\n".join(out_lines)


# ------------------------------------------------------------------ eval set
def load_eval(noise=0.08, seed=7):
    notes = [dict(n) for n in evalset.NOTES]
    rng = random.Random(seed)
    for n in notes:
        n["clean"] = n["text"]
        n["text"] = hwr_text(n["clean"], rng, noise) if noise > 0 else n["clean"]
    idx = {n["id"]: i for i, n in enumerate(notes)}
    N = len(notes)
    grade = np.zeros((N, N), np.int8)
    ltype = {}
    for i, a in enumerate(notes):
        for j, b in enumerate(notes):
            if i != j and a["cluster"] == b["cluster"] and not a["cluster"].startswith(("ff_", "solo_")):
                grade[i, j] = 2; ltype[(i, j)] = "topic"
    for a, b, t, g in evalset.LINKS:
        i, j = idx[a], idx[b]
        for x, y in ((i, j), (j, i)):
            grade[x, y] = max(grade[x, y], g); ltype[(x, y)] = t
    ff = [(idx[a], idx[b]) for a, b in evalset.FALSE_FRIENDS]
    return notes, grade, ltype, ff


# ------------------------------------------------------------------ tokenising
STOP = set("""a an and the of to in for on with at by from as is are was were be been it its this that these those
or if then than so not no do does did done can could should would will may might must i me my we our you your he she
they them his her their there here what which who whom when where why how all any some each other more most less very
just also only about into over after before up down out off again further once both few own same too s t re ll ve d m
w/ w x vs per via get got go went one two three four five""".split())
TOK_RE = re.compile(r"[a-z0-9]+")


def toks(text):
    return TOK_RE.findall(text.lower())


def content_toks(text):
    return [t for t in toks(text) if t not in STOP and not t.isdigit()]


# ------------------------------------------------------------------ lexicon
class Lexicon:
    def __init__(self, path=os.path.join(DATA, "lexicon.txt"), drop=None):
        self.parents, self.terms, self.names = {}, {}, {}
        self.amb = set()
        self.maxn = 1
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            cid, par, terms = [x.strip() for x in line.split("|", 2)]
            if drop and cid in drop:
                continue
            self.parents[cid] = [p.strip() for p in par.split(",") if p.strip()]
            tl = [t.strip() for t in terms.split(";") if t.strip()]
            plain = [t.lstrip("?=") for t in tl]
            eq = [t[1:] for t in tl if t.startswith("=")]
            self.names[cid] = eq[0] if eq else next((t for t in plain if " " in t), plain[0])  # long form, for expansion
            tl = [t.lstrip("=") for t in tl]
            for t in tl:
                amb = t.startswith("?"); t = t.lstrip("?")
                key = tuple(toks(t))
                if not key:
                    continue
                self.terms.setdefault(key, set()).add(cid)
                if amb:
                    self.amb.add(key)
                self.maxn = max(self.maxn, len(key))
        if drop:
            for c in self.parents:
                self.parents[c] = [p for p in self.parents[c] if p in self.parents]

    def match(self, tokens):
        """Greedy longest-match. Returns list of (start, end, concept set, ambiguous?)."""
        out, i = [], 0
        while i < len(tokens):
            for n in range(min(self.maxn, len(tokens) - i), 0, -1):
                key = tuple(tokens[i:i + n])
                if key in self.terms:
                    out.append((i, i + n, self.terms[key], key in self.amb)); i += n; break
            else:
                i += 1
        return out

    def surfaces(self, tokens, gate=2):
        """concept -> the words actually written on the page (for explanations)."""
        m = self.match(tokens)
        sure = {c for _, _, cs, a in m if not a for c in cs}
        out = {}
        for s, e, cs, amb in m:
            if amb and len(sure) < gate:
                continue
            for c in cs:
                out.setdefault(c, set()).add(" ".join(tokens[s:e]))
        return out

    def concepts(self, tokens, gate=2, with_parents=True):
        m = self.match(tokens)
        sure = set().union(*[c for _, _, c, a in m if not a]) if any(not a for *_, a in m) else set()
        got = Counter()
        for _, _, cs, amb in m:
            if amb and len(sure) < gate:
                continue
            for c in cs:
                got[c] += 1
        if with_parents:
            par = Counter()
            for c, k in got.items():
                for p in self.parents.get(c, []):
                    par[p] += k
            return got, par
        return got, Counter()


# ------------------------------------------------------------------ metrics
def evaluate(S, grade, ltype, ff, notes=None, ks=(1, 3, 5, 10), qmask=None):
    """S: n x n similarity, higher = more related. Diagonal ignored."""
    S = S.astype(np.float64).copy()
    n = S.shape[0]
    np.fill_diagonal(S, -np.inf)
    order = np.argsort(-S, axis=1, kind="stable")
    res = defaultdict(list)
    for i in range(n):
        rel = grade[i] > 0
        if not rel.any() or (qmask is not None and not qmask[i]):
            continue
        r = rel[order[i]]
        g = grade[i][order[i]]
        res["P@1"].append(r[:1].mean()); res["P@3"].append(r[:3].mean())
        res["R@5"].append(r[:5].sum() / rel.sum()); res["R@10"].append(r[:10].sum() / rel.sum())
        first = np.argmax(r) if r.any() else None
        res["MRR"].append(1.0 / (first + 1) if first is not None else 0.0)
        gains = (2.0 ** g[:10] - 1) / np.log2(np.arange(2, 12))
        ideal = np.sort(grade[i])[::-1][:10]
        idcg = ((2.0 ** ideal - 1) / np.log2(np.arange(2, 12))).sum()
        res["nDCG@10"].append(gains.sum() / idcg)
    out = {k: float(np.mean(v)) for k, v in res.items()}
    out["n_queries"] = len(res["MRR"])
    # per link type: hit@5 (directional)
    rank = np.empty_like(order)
    for i in range(n):
        rank[i, order[i]] = np.arange(n)
    bytype = defaultdict(list)
    for (i, j), t in ltype.items():
        bytype[t].append(rank[i, j] < 5)
    out["hit@5_by_type"] = {t: float(np.mean(v)) for t, v in sorted(bytype.items())}
    # by surface overlap (clean text): pairs sharing <=1 content word vs more
    if notes is not None:
        cs = [set(content_toks(x["clean"])) for x in notes]
        ov = defaultdict(list)
        for (i, j), t in ltype.items():
            shared = len(cs[i] & cs[j])
            ov["shares<=1 word" if shared <= 1 else "shares>=2 words"].append(rank[i, j] < 5)
        out["hit@5_by_overlap"] = {k: (float(np.mean(v)), len(v)) for k, v in sorted(ov.items())}
    # false friends: partner in top-3 of either side
    ffhit = [(rank[a, b] < 3) or (rank[b, a] < 3) for a, b in ff]
    out["FF@3"] = float(np.mean(ffhit))
    # suggestion calibration: top-3 per page with threshold
    pairs = []  # (score, relevant)
    for i in range(n):
        for j in order[i][:3]:
            pairs.append((S[i, j], grade[i, j] > 0, i))
    pairs.sort(key=lambda x: -x[0])
    linkable = {i for i in range(n) if (grade[i] > 0).any()}
    best = {0.8: 0.0, 0.9: 0.0, 0.95: 0.0}
    best_thr = {}
    tp = fp = 0
    covered = set()
    ap_num, nrel_total = 0.0, sum(1 for p in pairs if p[1])
    for s, r, i in pairs:
        if r:
            tp += 1; covered.add(i); ap_num += tp / (tp + fp)
        else:
            fp += 1
        prec = tp / (tp + fp)
        for p in best:
            if prec >= p and len(covered) / len(linkable) > best[p]:
                best[p] = len(covered) / len(linkable); best_thr[p] = (float(s), tp, fp)
    out["AP_top3"] = ap_num / max(1, nrel_total)
    out["coverage@prec"] = best
    out["thr@prec"] = best_thr
    return out


def fmt_row(name, r):
    t = r["hit@5_by_type"]; o = r.get("hit@5_by_overlap", {})
    low = o.get("shares<=1 word", (float("nan"), 0))[0]
    return (f"| {name} | {r['P@1']:.2f} | {r['P@3']:.2f} | {r['R@5']:.2f} | {r['R@10']:.2f} | {r['MRR']:.2f} | {r['nDCG@10']:.2f} | "
            f"{low:.2f} | {t.get('qa', 0):.2f} | {t.get('entity', 0):.2f} | {t.get('cont', 0):.2f} | {r['FF@3']:.2f} | "
            f"{r['AP_top3']:.2f} | {r['coverage@prec'][0.9]:.2f} |")


HEADER = ("| method | P@1 | P@3 | R@5 | R@10 | MRR | nDCG@10 | hit@5 low-overlap | hit@5 Q→A | hit@5 entity | hit@5 cont | "
          "false-friend@3 ↓ | AP(top-3) | coverage @ prec .9 |\n|" + "---|" * 15)
