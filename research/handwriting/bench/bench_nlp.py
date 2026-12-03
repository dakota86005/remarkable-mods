#!/usr/bin/env python3
"""Statistical NLP benchmarks on the synthetic corpus (x86 timings; see REPORT.md for A53 scaling).

  python3 bench_nlp.py corpus_5000.db [--json results/nlp_5000.json]

Measures: tokenisation, TF-IDF fit, distinctive terms per notebook, YAKE + a simple keyphrase
extractor, "related pages" (cosine on TF-IDF, top-5), burst detection over weekly term counts.
Quality: related-page precision@5 against the synthetic topic label; whether injected bursts are found.
Uses page_meta (synthetic ground truth) only for evaluation and timestamps.
"""
import argparse, json, math, re, resource, sqlite3, sys, time
from collections import Counter, defaultdict
import numpy as np
import scipy.sparse as sp

STOP = set("""a an and are as at be by for from has have he her his i if in into is it its me my no nor not of on or our
she so than that the their them then there these they this to too up us was we were what when where which who why will
with you your also just can should now still maybe probably really need want think seems here once again very each few
more most other some such only own same any both all how about over after before under good bad better worse today
tomorrow yesterday later soon morning evening week month next last early late plan check review discuss note follow
consider ensure start stop continue increase reduce repeat stable improving unclear likely possible important key main
overall""".split())
TOK = re.compile(r"[a-z][a-z0-9'+-]*[a-z0-9]|[a-z]", re.I)


def tokens(text):
    return [t.lower() for t in TOK.findall(text) if t.lower() not in STOP and len(t) > 1]


def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


class T:
    def __init__(self): self.r = {}
    def __call__(self, name):
        tt = self
        class C:
            def __enter__(s): s.t = time.perf_counter()
            def __exit__(s, *a): tt.r[name] = round((time.perf_counter() - s.t) * 1000, 2)
        return C()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db"); ap.add_argument("--json"); ap.add_argument("--table", default="pages")
    a = ap.parse_args()
    timer = T(); out = {"db": a.db}
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    with timer("load_rows"):
        rows = db.execute(f"SELECT p.rowid, p.entryId, p.handwrittenText, m.topic, m.created_ts, m.notebook FROM {a.table} p "
                          f"JOIN page_meta m ON m.pageId=p.pageId ORDER BY m.created_ts").fetchall()
    n = len(rows); out["pages"] = n
    texts = [r[2] for r in rows]; labels = [r[3] for r in rows]; nbs = [r[1] for r in rows]; ts = np.array([r[4] for r in rows])

    with timer("tokenise"):
        toks = [tokens(t) for t in texts]
    with timer("tfidf_fit"):
        vocab = {}
        indptr, indices, data = [0], [], []
        df = Counter()
        for tk in toks:
            c = Counter(tk)
            for w, k in c.items():
                j = vocab.setdefault(w, len(vocab)); indices.append(j); data.append(1 + math.log(k))
            df.update(c.keys()); indptr.append(len(indices))
        X = sp.csr_matrix((np.array(data, np.float32), np.array(indices), np.array(indptr)), shape=(n, len(vocab)))
        idf = np.zeros(len(vocab), np.float32)
        for w, j in vocab.items():
            idf[j] = math.log((1 + n) / (1 + df[w])) + 1
        X = X.multiply(idf).tocsr()
        norms = np.sqrt(X.multiply(X).sum(1)).A1; norms[norms == 0] = 1
        X = sp.diags(1 / norms) @ X
    out["vocab_size"] = len(vocab); out["tfidf_nnz"] = int(X.nnz)
    inv = {j: w for w, j in vocab.items()}

    # distinctive terms per notebook: tf-idf where the "documents" are notebooks
    with timer("distinctive_terms_per_notebook"):
        nb_ids = sorted(set(nbs)); nb_index = {b: i for i, b in enumerate(nb_ids)}
        M = sp.csr_matrix((np.ones(n), (np.array([nb_index[b] for b in nbs]), np.arange(n))), shape=(len(nb_ids), n))
        C = (M @ sp.csr_matrix((np.ones(len(data)), X.indices, X.indptr), shape=X.shape)).tocsr()  # doc counts per nb
        # weighted log-odds ratio with informative Dirichlet prior (Monroe, Colaresi & Quinn 2008):
        # notebook vs rest of corpus, z-scored, so template words common to many notebooks score low.
        tot = np.asarray(C.sum(0)).ravel().astype(np.float64); alpha = 0.01 * tot / tot.sum() * len(vocab) + 1e-3
        a0 = alpha.sum(); N = tot.sum()
        top = {}
        for i in range(len(nb_ids)):
            s_, e_ = C.indptr[i], C.indptr[i + 1]
            idx = C.indices[s_:e_]; yi = C.data[s_:e_].astype(np.float64); ni = yi.sum()
            yj = tot[idx] - yi; nj = N - ni
            d = (np.log((yi + alpha[idx]) / (ni + a0 - yi - alpha[idx])) - np.log((yj + alpha[idx]) / (nj + a0 - yj - alpha[idx])))
            var = 1 / (yi + alpha[idx]) + 1 / (yj + alpha[idx])
            z = d / np.sqrt(var)
            o = np.argsort(-z)[:8]
            top[nb_ids[i]] = [inv[idx[k]] for k in o]
    nbname = {r[1]: r[5] for r in rows}
    out["distinctive_examples"] = {nbname[k]: v for k, v in list(top.items())[:6]}

    # keyphrases: YAKE (pure python) vs a simple candidate-phrase scorer
    import yake
    kw = yake.KeywordExtractor(lan="en", n=2, top=5)
    sample = texts[: min(200, n)]
    with timer("yake_200_pages"):
        yk = [kw.extract_keywords(t) for t in sample]
    out["yake_ms_per_page"] = round(timer.r["yake_200_pages"] / len(sample), 2)
    out["yake_examples"] = [[k for k, _ in yk[i]] for i in range(3)]
    with timer("simple_keyphrase_all_pages"):
        # candidate bigrams/unigrams of non-stopwords scored by tf * idf (bigram idf = mean of unigram idf)
        kp = []
        for tk in toks:
            c = Counter(tk); c.update(" ".join(p) for p in zip(tk, tk[1:]))
            sc = {}
            for w, k in c.items():
                parts = w.split(" ")
                if any(p not in vocab for p in parts): continue
                sc[w] = k * np.mean([idf[vocab[p]] for p in parts]) * (1.3 if len(parts) == 2 else 1)
            kp.append(sorted(sc, key=sc.get, reverse=True)[:5])
    out["simple_kp_ms_per_page"] = round(timer.r["simple_keyphrase_all_pages"] / n, 3)
    out["simple_kp_examples"] = kp[:3]

    # related pages: cosine on tf-idf, top-5 for every page (sparse X X^T in blocks)
    with timer("related_pages_all_top5"):
        nbrs = np.zeros((n, 5), np.int64)
        XT = X.T.tocsc()
        B = 1000
        for s in range(0, n, B):
            S = (X[s:s + B] @ XT).toarray()
            for i in range(S.shape[0]): S[i, s + i] = -1
            idx = np.argpartition(-S, 5, axis=1)[:, :5]
            nbrs[s:s + B] = idx
    lab = np.array(labels)
    p5 = float(np.mean(lab[nbrs] == lab[:, None]))
    out["related_tfidf_p@5_same_topic"] = round(p5, 3)
    with timer("related_pages_single_query"):
        q = X[n // 2] @ XT; q = q.toarray().ravel(); np.argpartition(-q, 6)[:6]

    # burst detection: weekly doc-frequency per term; z-score vs trailing 12-week baseline; report top bursts
    with timer("burst_detection"):
        week = ((ts - ts.min()) // (7 * 86400)).astype(int); W = week.max() + 1
        Wm = sp.csr_matrix((np.ones(n), (week, np.arange(n))), shape=(W, n))
        bin_X = sp.csr_matrix((np.ones(X.nnz, np.float32), X.indices, X.indptr), shape=X.shape)
        counts = (Wm @ bin_X).toarray()  # W x V
        pages_per_week = np.bincount(week, minlength=W)[:, None].clip(1)
        rate = counts / pages_per_week
        keep = np.where(counts.sum(0) >= 20)[0]
        R = rate[:, keep]
        bursts = []
        win = 12
        cs = np.cumsum(np.vstack([np.zeros((1, R.shape[1])), R]), 0)
        cs2 = np.cumsum(np.vstack([np.zeros((1, R.shape[1])), R * R]), 0)
        for w in range(win, W):
            mu = (cs[w] - cs[w - win]) / win
            var = (cs2[w] - cs2[w - win]) / win - mu * mu
            z = (R[w] - mu) / np.sqrt(var + 1e-3)
            for j in np.where((z > 4) & (counts[w, keep] >= 3))[0]:
                bursts.append((int(w), inv[keep[j]], float(z[j])))
    agg = defaultdict(list)
    for w, t, z in bursts: agg[t].append((w, z))
    ranked = sorted(agg.items(), key=lambda kv: -max(z for _, z in kv[1]))
    out["bursts_top"] = [(t, min(w for w, _ in v), max(w for w, _ in v), round(max(z for _, z in v), 1)) for t, v in ranked[:15]]
    out["weeks"] = int(W)
    # where injected bursts actually are (synthetic ground truth)
    truth = {}
    for topic in ("clin:resp", "read:stoicism", "meet:audit"):
        wk = week[lab == topic]
        hist = np.bincount(wk, minlength=W)
        truth[topic] = int(np.argmax(np.convolve(hist, np.ones(8), "same")))
    out["injected_burst_peak_week"] = truth
    sig = {"clin:resp": {"copd", "emphysema", "exacerbation", "lrti", "wheeze", "salbutamol", "spirometry", "sputum", "fev1"},
           "read:stoicism": {"stoicism", "stoic", "seneca", "epictetus", "aurelius", "virtue", "meditations", "equanimity"},
           "meet:audit": {"audit", "re-audit", "qi", "pdsa", "governance", "standards", "baseline", "improvement"}}
    out["injected_burst_detected"] = {k: sorted({t for t, v in agg.items() if t in sig[k] and any(abs(w - truth[k]) <= 8 for w, _ in v)})
                                      for k in sig}
    out["timings_ms"] = timer.r
    out["max_rss_mb"] = round(rss_mb(), 1)
    print(json.dumps(out, indent=1, default=str))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
