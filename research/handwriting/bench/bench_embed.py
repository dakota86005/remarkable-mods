#!/usr/bin/env python3
"""Embedding benchmarks: throughput, memory, k-NN, and a semantic-vs-lexical quality spot check.

  python3 bench_embed.py --db corpus_5000.db --models-dir ../models --all     # runs every model in its own process
  python3 bench_embed.py --db corpus_5000.db --models-dir ../models --model potion

Models (weights obtained from npm/S3 mirrors because huggingface.co is blocked by this sandbox's proxy; see REPORT):
  potion  : Model2Vec potion-base-8M (static token table 29528x256, mean pooling; no transformer)
  minilm  : all-MiniLM-L6-v2 ONNX fp32 (Chroma's export), mean pooling
  minilm8 : same, dynamically quantised to int8 here with onnxruntime.quantization
  bge8    : bge-small-en-v1.5 ONNX int8 (Xenova export, dynamically quantised), CLS pooling
Each model is timed single-threaded (the honest proxy for one A53 core) and with 4 threads.
"""
import argparse, json, os, re, resource, sqlite3, subprocess, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# Set A: wording that partly overlaps the corpus vocabulary. Set B: paraphrases chosen so that few or none of the
# query words occur in the target pages (the case where lexical search fails and embeddings should help).
QUERIES_A = [
    ("heart attack", "clin:cardio"), ("kidney problems", "clin:renal"), ("breathing difficulty and lung disease", "clin:resp"),
    ("blood sugar control", "clin:diabetes"), ("feeling sad and hopeless", "clin:psych"), ("broken hip after a fall", "clin:ortho"),
    ("ancient philosophy about controlling emotions", "read:stoicism"), ("artificial intelligence and neural nets", "read:ml"),
    ("fall of ancient Rome", "read:history"), ("building better routines", "read:habits"),
    ("shift swaps and staffing gaps", "meet:rota"), ("software release planning", "meet:app"),
    ("chores and errands", "todo"), ("personal feelings diary", "journal")]
QUERIES_B = [
    ("cardiac event", "clin:cardio"), ("nephrology", "clin:renal"), ("lung flare-up", "clin:resp"),
    ("glucose management", "clin:diabetes"), ("sadness and hopelessness", "clin:psych"), ("femur break in an elderly person", "clin:ortho"),
    ("philosophy of accepting what you cannot change", "read:stoicism"), ("artificial intelligence", "read:ml"),
    ("collapse of an ancient civilisation", "read:history"), ("self-improvement through small daily actions", "read:habits"),
    ("who covers which weekend", "meet:rota"), ("shipping the software product", "meet:app"),
    ("errands", "todo"), ("emotions and gratitude", "journal")]
QUERIES = QUERIES_A + QUERIES_B
STOP = set("a an and the of to in for on with after about is are my what you who which cannot through".split())


def rss_mb():
    """current resident set size (MB) from /proc; ru_maxrss would hide deltas after numpy/onnx imports"""
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def load(db):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = c.execute("SELECT p.rowid, p.handwrittenText, m.topic FROM pages p JOIN page_meta m ON m.pageId=p.pageId ORDER BY p.rowid").fetchall()
    return c, rows


# ---------------------------------------------------------------- models
class Potion:
    def __init__(self, d):
        from safetensors.numpy import load_file
        from tokenizers import Tokenizer, models, normalizers, pre_tokenizers
        self.E = load_file(os.path.join(d, "model.safetensors"))["embeddings"]
        vocab = {w.rstrip("\n"): i for i, w in enumerate(open(os.path.join(d, "vocab.txt"), encoding="utf-8"))}
        tok = Tokenizer(models.WordPiece(vocab, unk_token="[UNK]"))
        tok.normalizer = normalizers.BertNormalizer(lowercase=True)
        tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
        self.tok = tok; self.unk = vocab.get("[UNK]", -1); self.dim = self.E.shape[1]

    def encode(self, texts, query=False):
        out = np.zeros((len(texts), self.dim), np.float32)
        for i, e in enumerate(self.tok.encode_batch(texts)):
            ids = [t for t in e.ids if t != self.unk][:512]
            if ids:
                v = self.E[ids].mean(0); out[i] = v / (np.linalg.norm(v) + 1e-9)
        return out


class Onnx:
    def __init__(self, path, tokjson, pooling, threads, maxlen=256, qprefix=""):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        so = ort.SessionOptions(); so.intra_op_num_threads = threads; so.inter_op_num_threads = 1
        self.s = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.s.get_inputs()}
        self.tok = Tokenizer.from_file(tokjson); self.tok.enable_truncation(maxlen); self.tok.no_padding()
        self.pooling = pooling; self.qprefix = qprefix

    def encode(self, texts, query=False, batch=8):
        if query and self.qprefix: texts = [self.qprefix + t for t in texts]
        outs = []
        for s in range(0, len(texts), batch):
            enc = self.tok.encode_batch(texts[s:s + batch]); L = max(len(e.ids) for e in enc)
            ids = np.zeros((len(enc), L), np.int64); am = np.zeros_like(ids)
            for i, e in enumerate(enc): ids[i, :len(e.ids)] = e.ids; am[i, :len(e.ids)] = 1
            feed = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in self.inputs: feed["token_type_ids"] = np.zeros_like(ids)
            h = self.s.run(None, feed)[0]
            v = h[:, 0] if self.pooling == "cls" else (h * am[..., None]).sum(1) / am.sum(1, keepdims=True)
            outs.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.vstack(outs).astype(np.float32)


def make(name, md, threads):
    if name == "potion":
        return Potion(os.path.join(md, "potion/package"))
    if name in ("minilm", "minilm8"):
        p = os.path.join(md, "minilm/onnx/model.onnx")
        if name == "minilm8":
            q = os.path.join(md, "minilm/onnx/model_int8.onnx")
            if not os.path.exists(q):
                from onnxruntime.quantization import quantize_dynamic, QuantType
                quantize_dynamic(p, q, weight_type=QuantType.QInt8)
            p = q
        return Onnx(p, os.path.join(md, "minilm/onnx/tokenizer.json"), "mean", threads)
    if name == "bge8":
        return Onnx(os.path.join(md, "bge/package/bge-small-en-v1.5-q8.onnx"), os.path.join(md, "bge/package/bge-small-en-v1.5-tokenizer.json"),
                    "cls", threads, qprefix="Represent this sentence for searching relevant passages: ")
    raise SystemExit("unknown model " + name)


# ---------------------------------------------------------------- one model, one process
def run_model(a):
    import onnxruntime, tokenizers, safetensors  # import first so the RSS delta measures the model, not the libraries
    conn, rows = load(a.db)
    texts = [r[1] for r in rows]; labels = np.array([r[2] for r in rows])
    res = {"model": a.model, "pages": len(rows)}
    base = rss_mb()
    t = time.perf_counter(); m = make(a.model, a.models_dir, 1); res["load_s"] = round(time.perf_counter() - t, 3)
    res["rss_after_load_mb"] = round(rss_mb() - base, 1)
    sample = texts[: a.sample]
    ntok = sum(min(256, len(e.ids)) for e in (m.tok.encode_batch(sample)))
    for th in (1, 4):
        if a.model != "potion" and th != 1:
            m = make(a.model, a.models_dir, th)
        if a.model == "potion" and th != 1:
            continue  # static lookup is single-threaded numpy
        m.encode(sample[:8])
        t = time.perf_counter(); m.encode(sample); dt = time.perf_counter() - t
        res[f"pages_per_s_{th}t"] = round(len(sample) / dt, 1)
        res[f"tokens_per_s_{th}t"] = round(ntok / dt, 0)
    res["avg_tokens_per_page_trunc256"] = round(ntok / len(sample), 1)
    res["rss_after_encode_mb"] = round(rss_mb() - base, 1)
    res["process_peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    # embed whole corpus for quality (4 threads)
    t = time.perf_counter(); E = m.encode(texts); res["embed_corpus_s_4t"] = round(time.perf_counter() - t, 1)
    np.save(os.path.join(a.cache, f"emb_{a.model}_{len(rows)}.npy"), E)
    Q = m.encode([q for q, _ in QUERIES], query=True)
    res["quality"] = evaluate(conn, rows, labels, E, Q)
    # related pages via embeddings: p@5 same topic
    S = E @ E.T; np.fill_diagonal(S, -1); nb = np.argpartition(-S, 5, axis=1)[:, :5]
    res["related_emb_p@5_same_topic"] = round(float(np.mean(labels[nb] == labels[:, None])), 3)
    print(json.dumps(res))


def fts_top(conn, q, k=10):
    terms = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOP]
    expr = " OR ".join(f'"{w}"' for w in terms)
    return [r[0] for r in conn.execute("SELECT rowid FROM pages WHERE pages MATCH ? ORDER BY bm25(pages,0,0,1,0,1,2,1,0) LIMIT ?", (expr, k))], terms


def evaluate(conn, rows, labels, E, Q, k=10):
    rowid_to_i = {r[0]: i for i, r in enumerate(rows)}
    lower = [r[1].lower() for r in rows]
    out = []
    for (q, target), qv in zip(QUERIES, Q):
        lex, terms = fts_top(conn, q, k)
        lex_i = [rowid_to_i[r] for r in lex]
        sem_i = list(np.argsort(-(E @ qv))[:k])
        # reciprocal rank fusion of lexical + semantic
        lex50, _ = fts_top(conn, q, 50); lex50 = [rowid_to_i[r] for r in lex50]
        sem50 = list(np.argsort(-(E @ qv))[:50])
        sc = {}
        for lst in (lex50, sem50):
            for rnk, i in enumerate(lst): sc[i] = sc.get(i, 0) + 1 / (60 + rnk)
        hyb_i = sorted(sc, key=sc.get, reverse=True)[:k]
        has_term = lambda i: any(re.search(r"\b" + re.escape(t) + r"\b", lower[i]) for t in terms)
        rel = labels == target
        lex_all, _ = fts_top(conn, q, 100000); lex_all = [rowid_to_i[r] for r in lex_all]
        sem_all = np.argsort(-(E @ qv))
        out.append(dict(q=q, target=target, set="A" if (q, target) in QUERIES_A else "B",
                        lex_recall_all_matches=round(float(rel[lex_all].sum() / rel.sum()), 2),
                        sem_recall_at_100=round(float(rel[sem_all[:100]].sum() / min(100, rel.sum())), 2),
                        lex_p10=round(float(np.mean(labels[lex_i] == target)) if lex_i else 0.0, 2), lex_n=len(lex_i),
                        sem_p10=round(float(np.mean(labels[sem_i] == target)), 2),
                        hyb_p10=round(float(np.mean(labels[hyb_i] == target)), 2),
                        sem_hits_without_query_terms=int(sum(1 for i in sem_i if labels[i] == target and not has_term(i)))))
    return out


# ---------------------------------------------------------------- kNN at 20k
def knn_bench(dim=256, n=20000, reps=50):
    rng = np.random.default_rng(0)
    E = rng.standard_normal((n, dim), dtype=np.float32); E /= np.linalg.norm(E, axis=1, keepdims=True)
    q = E[123] + 0.1 * rng.standard_normal(dim, dtype=np.float32)
    r = {"n": n, "dim": dim}
    t = time.perf_counter()
    for _ in range(reps): np.argpartition(-(E @ q), 10)[:10]
    r["numpy_f32_ms"] = round((time.perf_counter() - t) / reps * 1000, 3)
    E8 = np.clip(np.round(E * 127 / np.abs(E).max()), -127, 127).astype(np.int8); q8 = np.clip(np.round(q * 127 / np.abs(q).max()), -127, 127).astype(np.int8)
    t = time.perf_counter()
    for _ in range(reps): np.argpartition(-(E8.astype(np.int32) @ q8.astype(np.int32)), 10)[:10]
    r["numpy_int8_ms"] = round((time.perf_counter() - t) / reps * 1000, 3)
    r["f32_matrix_mb"] = round(E.nbytes / 1e6, 1); r["int8_matrix_mb"] = round(E8.nbytes / 1e6, 1)
    try:
        import sqlite_vec
        db = sqlite3.connect(":memory:"); db.enable_load_extension(True); sqlite_vec.load(db)
        db.execute(f"CREATE VIRTUAL TABLE v USING vec0(embedding float[{dim}])")
        t = time.perf_counter()
        db.executemany("INSERT INTO v(rowid, embedding) VALUES (?,?)", ((i + 1, E[i].tobytes()) for i in range(n)))
        r["sqlite_vec_insert_s"] = round(time.perf_counter() - t, 2)
        t = time.perf_counter()
        for _ in range(reps): db.execute("SELECT rowid, distance FROM v WHERE embedding MATCH ? AND k = 10", (q.tobytes(),)).fetchall()
        r["sqlite_vec_f32_ms"] = round((time.perf_counter() - t) / reps * 1000, 3)
        db.execute(f"CREATE VIRTUAL TABLE vb USING vec0(embedding bit[{dim}])")
        db.executemany("INSERT INTO vb(rowid, embedding) VALUES (?, vec_quantize_binary(?))", ((i + 1, E[i].tobytes()) for i in range(n)))
        t = time.perf_counter()
        for _ in range(reps): db.execute("SELECT rowid FROM vb WHERE embedding MATCH vec_quantize_binary(?) AND k = 50", (q.tobytes(),)).fetchall()
        r["sqlite_vec_binary_k50_ms"] = round((time.perf_counter() - t) / reps * 1000, 3)
        r["sqlite_vec_version"] = db.execute("select vec_version()").fetchone()[0]
    except Exception as e:
        r["sqlite_vec_error"] = repr(e)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "corpus_5000.db"))
    ap.add_argument("--models-dir", default=os.path.join(HERE, "..", "models"))
    ap.add_argument("--model"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--sample", type=int, default=200)
    ap.add_argument("--cache", default=os.path.join(HERE, "results"))
    ap.add_argument("--json", default=os.path.join(HERE, "results", "embed.json"))
    a = ap.parse_args()
    if a.model:
        return run_model(a)
    if a.all:
        allres = {"knn": {d: knn_bench(d) for d in (256, 384)}}
        print(json.dumps(allres["knn"]), flush=True)
        for m in ("potion", "minilm", "minilm8", "bge8"):
            p = subprocess.run([sys.executable, __file__, "--db", a.db, "--models-dir", a.models_dir, "--model", m,
                                "--sample", str(a.sample), "--cache", a.cache], capture_output=True, text=True)
            if p.returncode:
                print(p.stderr[-2000:]); allres[m] = {"error": p.stderr[-500:]}; continue
            allres[m] = json.loads(p.stdout.strip().splitlines()[-1]); print(m, json.dumps({k: v for k, v in allres[m].items() if k != "quality"}), flush=True)
        json.dump(allres, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
