#!/usr/bin/env python3
"""Misrecognition-tolerant search quality: recall/precision of exact vs prefix vs derived-clean vs fuzzy lookups.

  python3 bench_fuzzy_quality.py corpus_5000.db work/derived_5000.db

Ground truth = pages whose *clean* (pre-noise) text contains the term as a word (page_meta.clean_text).
Variants:
  native_exact   : MATCH '"term"' on the native table (tokenizer keeps punctuation attached: 'troponin,' != 'troponin')
  native_prefix  : MATCH 'term*' on the native table
  derived_exact  : MATCH on the derived unicode61 index (punctuation separates tokens)
  fuzzy_k        : derived index, OR of vocabulary terms within Levenshtein k (k=1 for len<8 else 2), found via the
                   trigram index over the vocabulary (same algorithm as ftsbench.c)
  trigram_sub    : substring of the term (first 6 chars) via the trigram index
"""
import re, sqlite3, sys, json

TERMS = ["troponin", "metformin", "clopidogrel", "atorvastatin", "salbutamol", "ipratropium", "spirometry",
         "creatinine", "dialysis", "sertraline", "mirtazapine", "hemiarthroplasty", "enoxaparin", "delirium",
         "retinopathy", "neuropathy", "gliclazide", "empagliflozin", "doxycycline", "palpitations",
         "stoicism", "equanimity", "impermanence", "regularisation", "backprop", "byzantium", "aqueducts",
         "governance", "stakeholders", "onboarding", "handover", "locum", "prescription", "passport"]


def lev(a, b):
    if abs(len(a) - len(b)) > 2: return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def main(native, derived):
    nat = sqlite3.connect(f"file:{native}?mode=ro", uri=True)
    der = sqlite3.connect(f"file:{derived}?mode=ro", uri=True)
    # map native rowid <-> derived doc id via pageId
    pid_nat = dict(nat.execute("SELECT rowid, pageId FROM pages"))
    pid_der = dict(der.execute("SELECT id, pageId FROM doc"))
    clean = {p: t.lower() for p, t in nat.execute("SELECT pageId, clean_text FROM page_meta")}
    rows, tot = [], {}
    for term in TERMS:
        truth = {p for p, t in clean.items() if re.search(r"\b" + term + r"\b", t)}
        if not truth: continue
        def ev(pids):
            pids = set(pids); tp = len(pids & truth)
            return round(tp / len(truth), 3), round(tp / len(pids), 3) if pids else 1.0
        r = {"term": term, "truth": len(truth)}
        r["native_exact"] = ev(pid_nat[x] for (x,) in nat.execute("SELECT rowid FROM pages WHERE pages MATCH ?", (f'"{term}"',)))
        r["native_prefix"] = ev(pid_nat[x] for (x,) in nat.execute("SELECT rowid FROM pages WHERE pages MATCH ?", (f'"{term}"*',)))
        r["derived_exact"] = ev(pid_der[x] for (x,) in der.execute("SELECT rowid FROM w WHERE w MATCH ?", (f'body:"{term}"',)))
        k = 1 if len(term) < 8 else 2
        grams = " OR ".join(f'"{term[i:i+3]}"' for i in range(len(term) - 2))
        cands = [t for (t,) in der.execute("SELECT term.t FROM term_tri JOIN term ON term.id=term_tri.rowid WHERE term_tri MATCH ? "
                                           "AND abs(length(term.t)-?) <= ?", (grams, len(term), k))]
        exp = [t for t in cands if lev(term, t) <= k]
        r["fuzzy_terms"] = len(exp)
        r["fuzzy_k"] = ev(pid_der[x] for (x,) in der.execute("SELECT rowid FROM w WHERE w MATCH ?", ("body:(" + " OR ".join(f'"{t}"' for t in exp) + ")",))) if exp else (0, 1)
        r["trigram_sub6"] = ev(pid_der[x] for (x,) in der.execute("SELECT rowid FROM tri WHERE tri MATCH ?", (f'"{term[:6]}"',)))
        rows.append(r)
        for v in ("native_exact", "native_prefix", "derived_exact", "fuzzy_k", "trigram_sub6"):
            tot.setdefault(v, []).append(r[v])
    summary = {v: {"mean_recall": round(sum(a for a, _ in xs) / len(xs), 3), "mean_precision": round(sum(b for _, b in xs) / len(xs), 3)} for v, xs in tot.items()}
    for r in rows: print(json.dumps(r))
    print(json.dumps(summary, indent=1))
    return rows, summary


if __name__ == "__main__":
    rows, summary = main(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3: json.dump({"rows": rows, "summary": summary}, open(sys.argv[3], "w"), indent=1)
