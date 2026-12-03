#!/usr/bin/env python3
"""Cost of each linking method per page, single-threaded on this x86 box, for scaling to the A53.

  python3 -I scripts/bench_cost.py
"""
import os, sys, time, resource
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("OMP_NUM_THREADS", "1")
from common import Lexicon, content_toks, load_eval, toks  # noqa
import methods as M  # noqa


def rss():
    for l in open("/proc/self/status"):
        if l.startswith("VmRSS"):
            return int(l.split()[1]) / 1024


def timeit(f, reps=5):
    best = 1e9
    for _ in range(reps):
        t = time.perf_counter(); f(); best = min(best, time.perf_counter() - t)
    return best


notes, *_ = load_eval(0.08)
texts = [n["text"] for n in notes] * 4  # 564 pages
n = len(texts)
print(f"{n} pages, mean {np.mean([len(t.split()) for t in texts]):.0f} words/page\n")
print("| step | x86 1 thread, ms/page | note |\n|---|---|---|")

# lexical pipeline
raw = [content_toks(t) for t in texts]
r0 = rss(); fz = M.Fuzzy(raw); lex = Lexicon()
print(f"| fuzzy vocabulary load | — | {len(fz.known_list):,} known words, +{rss() - r0:.0f} MB RSS in Python |")
fz.cache.clear()
t = timeit(lambda: [fz.normalise(toks(x)) for x in texts], reps=1)
print(f"| fuzzy normalise (cold cache, rapidfuzz scan) | {1000 * t / n:.2f} | brute-force scan per unknown token; a trigram index in C is far cheaper |")
t = timeit(lambda: [fz.normalise(toks(x)) for x in texts])
print(f"| fuzzy normalise (warm cache) | {1000 * t / n:.3f} | |")
allf = [fz.normalise(toks(x)) for x in texts]
t = timeit(lambda: [M.concept_tokens(a, lex) for a in allf])
print(f"| lexicon concept match | {1000 * t / n:.3f} | greedy n-gram hash lookups |")

# static embeddings
for name in ["potion8"]:
    e = M.make_embedder(name)
    t = timeit(lambda: e.encode(texts))
    print(f"| {name} encode (HF tokenizers + numpy mean) | {1000 * t / n:.3f} | |")
try:
    from model2vec_rs import StaticModel as RS
    m = RS.from_pretrained(os.path.join(M.MODELS, "potion32/package/models"))
    t = timeit(lambda: m.encode(texts))
    print(f"| potion-32M encode, model2vec-rs (Rust) | {1000 * t / n:.3f} | native code: the closest proxy for a C/Rust helper |")
except Exception as ex:  # noqa
    print("| model2vec-rs | n/a |", ex, "|")

# transformers (1 thread and 4 threads)
for name in ["minilm8", "bge8", "granite8"]:
    for th in (1, 4):
        e = M.make_embedder(name)
        e.s = None
        import onnxruntime as ort
        so = ort.SessionOptions(); so.intra_op_num_threads = th; so.log_severity_level = 3
        path = {"minilm8": os.path.join(M.OLD_MODELS, "minilm/onnx/model_int8.onnx"),
                "bge8": os.path.join(M.OLD_MODELS, "bge/package/bge-small-en-v1.5-q8.onnx"),
                "granite8": os.path.join(M.MODELS, "granite/package/model.onnx")}[name]
        e.s = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
        sub = texts[:141]
        t = timeit(lambda: e.encode(sub, batch=1), reps=2)
        print(f"| {name} encode, {th} thread(s), batch 1 | {1000 * t / len(sub):.1f} | |")

# link query: brute-force cosine top-k over N pages
for N in (1000, 5000, 20000):
    X = np.random.default_rng(0).standard_normal((N, 256)).astype(np.float32)
    q = X[:1]
    t = timeit(lambda: np.argpartition(-(X @ q.T)[:, 0], 10)[:10], reps=20)
    print(f"| top-10 neighbours over {N:,} pages, 256-d f32 | {1000 * t:.3f} (per query) | |")
    Xi = (X * 40).astype(np.int8)
    t = timeit(lambda: np.argpartition(-(Xi.astype(np.int32) @ Xi[0].astype(np.int32)), 10)[:10], reps=20)
    print(f"| same, int8 vectors | {1000 * t:.3f} (per query) | {Xi.nbytes / 1e6:.1f} MB |")
print(f"\npeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
