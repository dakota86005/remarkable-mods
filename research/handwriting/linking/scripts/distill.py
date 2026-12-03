#!/usr/bin/env python3
"""Model2Vec-style distillation without PyTorch (teacher runs in ONNX Runtime, training in JAX).

Stages
  vocab      build student vocabularies: base (potion WordPiece), +umls (frequent clinical words), +personal
  tokens     teacher-embed every vocabulary entry  ->  models/distilled/<name>/   (the plain model2vec step)
  featurize  teacher-embed a training corpus (UMLS clinical definitions + aliases + non-eval template pages)
  train      tokenlearn-style regression onto teacher sentence vectors, optionally + contrastive alias pairs

Student format: E.npy (V x d float32), w.npy (V token weights), vocab.txt.  Inference = WordPiece over vocab,
weighted mean of rows, L2 normalise. That is exactly what a 200-line C helper would do on the tablet.
"""
import argparse, json, math, os, random, re, sqlite3, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, MODELS, OLD_MODELS, Lexicon, toks  # noqa
import evalset  # noqa

DIST = os.path.join(MODELS, "distilled")
BASE_VOCAB = os.path.join(OLD_MODELS, "potion/package/vocab.txt")


# ---------------------------------------------------------------- student
class Student:
    def __init__(self, d, runtime_idf=False):
        from tokenizers import Tokenizer, models, normalizers, pre_tokenizers
        self.vocab = [l.rstrip("\n") for l in open(os.path.join(d, "vocab.txt"), encoding="utf-8")]
        self.E = np.load(os.path.join(d, "E.npy"))
        self.w = np.load(os.path.join(d, "w.npy")) if os.path.exists(os.path.join(d, "w.npy")) else np.ones(len(self.vocab), np.float32)
        v = {t: i for i, t in enumerate(self.vocab)}
        tok = Tokenizer(models.WordPiece(v, unk_token="[UNK]", max_input_chars_per_word=40))
        tok.normalizer = normalizers.BertNormalizer(lowercase=True)
        tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
        self.tok, self.skip = tok, {v.get(t, -1) for t in ("[UNK]", "[CLS]", "[SEP]", "[PAD]")}
        self.runtime_idf = runtime_idf

    def ids(self, texts):
        return [[i for i in e.ids if i not in self.skip][:512] for e in self.tok.encode_batch(texts)]

    def encode(self, texts):
        I = self.ids(texts)
        w = self.w
        if self.runtime_idf:  # weight tokens by IDF over the texts being indexed (the library itself)
            df = np.zeros(len(self.vocab))
            for ids in I:
                df[list(set(ids))] += 1
            w = np.log((1 + len(I)) / (1 + df)) + 1
        out = np.zeros((len(texts), self.E.shape[1]), np.float32)
        for k, ids in enumerate(I):
            if ids:
                ww = w[ids][:, None]
                out[k] = (self.E[ids] * ww).sum(0) / (ww.sum() + 1e-9)
        return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-9)


def teacher(name):
    import methods as M
    return M.make_embedder(name)


# ---------------------------------------------------------------- vocab
def build_vocab(a):
    base = [l.rstrip("\n") for l in open(BASE_VOCAB, encoding="utf-8")]
    have = set(base)
    um = json.load(open(os.path.join(DATA, "umls_mined.json")))
    extra = []
    for w, c in um["words"]:
        if len(extra) >= a.n_umls:
            break
        if c >= 3 and 3 <= len(w) <= 25 and w.isalpha() and w not in have:
            extra.append(w); have.add(w)
    open(os.path.join(DATA, "vocab_umls.txt"), "w").write("\n".join(base + extra) + "\n")
    # personal: lexicon single-token terms + every word of >= 3 letters in the library (clean text)
    pers = []
    for k in Lexicon().terms:
        for t in k:
            if t.isalpha() and len(t) >= 2 and t not in have:
                pers.append(t); have.add(t)
    for n in evalset.NOTES:
        for t in toks(n["text"]):
            if t.isalpha() and len(t) >= 3 and t not in have:
                pers.append(t); have.add(t)
    open(os.path.join(DATA, "vocab_personal.txt"), "w").write("\n".join(base + extra + pers) + "\n")
    print(len(base), "base +", len(extra), "umls +", len(pers), "personal")


# ---------------------------------------------------------------- plain distillation of the vocabulary
def tokens_stage(a):
    t = teacher(a.teacher)
    vocab = [l.rstrip("\n") for l in open(a.vocab, encoding="utf-8")]
    strs = [v[2:] if v.startswith("##") else v for v in vocab]
    special = [v.startswith("[") and v.endswith("]") for v in vocab]
    t0 = time.time()
    H = np.zeros((len(vocab), 0), np.float32)
    outs = []
    B = 512
    for s in range(0, len(strs), B):
        enc = [e.ids for e in t.tok.encode_batch(strs[s:s + B])]
        h, am = t.hidden(enc)
        outs.append(((h * am[..., None]).sum(1) / am.sum(1, keepdims=True)).astype(np.float32))  # mean incl. specials
    H = np.vstack(outs)
    H[np.array(special)] = 0
    print(f"teacher-embedded {len(vocab)} entries in {time.time() - t0:.0f}s")
    out = os.path.join(DIST, a.name); os.makedirs(out, exist_ok=True)
    np.save(os.path.join(out, "H_raw.npy"), H)
    # PCA to d dims
    mu = H[~np.array(special)].mean(0)
    Hc = H - mu
    U, S, Vt = np.linalg.svd(Hc[~np.array(special)], full_matrices=False)
    E = (Hc @ Vt[:a.dim].T).astype(np.float32)
    E[np.array(special)] = 0
    # SIF weights by Zipf rank (model2vec default, sif 1e-4) -- base vocab order approximates frequency
    rank = np.arange(len(vocab)) + 2
    p = (1 / rank) / (1 / rank).sum()
    w = (1e-4 / (1e-4 + p)).astype(np.float32)
    np.save(os.path.join(out, "E.npy"), E); np.save(os.path.join(out, "w.npy"), w)
    open(os.path.join(out, "vocab.txt"), "w", encoding="utf-8").write("\n".join(vocab) + "\n")
    json.dump({"teacher": a.teacher, "vocab": a.vocab, "dim": a.dim, "stage": "tokens"}, open(os.path.join(out, "meta.json"), "w"))
    print("saved", out, E.shape)


# ---------------------------------------------------------------- corpus featurisation
def featurize(a):
    um = json.load(open(os.path.join(DATA, "umls_mined.json")))
    rng = random.Random(0)
    texts = um["defs"][:a.n_defs]
    al = [p for pr in um["pairs"][:a.n_alias] for p in pr]
    texts += al
    # non-eval, non-clinical template pages from the earlier benchmark corpus (reading / journal / meetings / todo)
    db = os.path.join(os.path.dirname(MODELS), "..", "bench", "corpus_5000.db")
    if os.path.exists(db):
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        rows = c.execute("SELECT p.handwrittenText FROM pages p JOIN page_meta m ON m.pageId=p.pageId").fetchall()
        rows = [r[0] for r in rows]; rng.shuffle(rows)
        texts += rows[:a.n_pages]
    t = teacher(a.teacher)
    t0 = time.time()
    Y = t.encode(texts, batch=32)
    print(f"featurized {len(texts)} texts in {time.time() - t0:.0f}s")
    np.savez(os.path.join(DATA, f"feat_{a.teacher}.npz"), Y=Y, texts=np.array(texts, dtype=object))


# ---------------------------------------------------------------- training (JAX)
def pad(I, L=64):
    X = np.zeros((len(I), L), np.int32); M = np.zeros((len(I), L), np.float32)
    for k, ids in enumerate(I):
        ids = ids[:L]; X[k, :len(ids)] = ids; M[k, :len(ids)] = 1
    return X, M


def train(a):
    import jax, jax.numpy as jnp
    src = os.path.join(DIST, a.init)
    st = Student(src)
    E0 = st.E.astype(np.float32); V, d = E0.shape
    f = np.load(os.path.join(DATA, f"feat_{a.teacher}.npz"), allow_pickle=True)
    texts, Y = list(f["texts"]), f["Y"].astype(np.float32)
    if a.library_until:  # the owner's own pages up to the last sync, embedded by the teacher (no gold labels used)
        from common import load_eval
        lib = [n["text"] for n in load_eval(0.08)[0] if n["date"] <= a.library_until]
        Yl = teacher(a.teacher).encode(lib)
        texts += lib * a.lib_rep; Y = np.vstack([Y] + [Yl] * a.lib_rep)
        print(len(lib), "library pages added x", a.lib_rep)
    # targets: teacher vectors projected to d dims by PCA (as tokenlearn does), then normalised
    mu = Y.mean(0); _, _, Vt = np.linalg.svd(Y - mu, full_matrices=False)
    T = (Y - mu) @ Vt[:d].T; T /= np.linalg.norm(T, axis=1, keepdims=True)
    X, Mk = pad(st.ids(texts))
    # contrastive pairs
    P = None
    if a.pairs:
        um = json.load(open(os.path.join(DATA, "umls_mined.json")))
        pairs = [p for p in um["pairs"] if len(p[0]) <= 10][:a.n_pairs] if a.pairs == "umls_abbr" else um["pairs"][:a.n_pairs]
        if a.pairs == "lexicon":  # Claude-curated lexicon: every term paired with its concept's long name (LEAKY upper bound)
            lex = Lexicon(); pairs = []
            inv = {}
            for k, cs in lex.terms.items():
                for c in cs:
                    inv.setdefault(c, []).append(" ".join(k))
            for c, ts in inv.items():
                for t in ts:
                    if t != lex.names[c]:
                        pairs.append((t, lex.names[c]))
        PA, PAm = pad(st.ids([p[0] for p in pairs]), 24); PB, PBm = pad(st.ids([p[1] for p in pairs]), 24)
        P = (PA, PAm, PB, PBm)
        print(len(pairs), "contrastive pairs, e.g.", pairs[:4])
    logw0 = np.log(np.maximum(st.w, 1e-6)).astype(np.float32)
    # linear map from token-PCA space to target-PCA space, initialised by least squares
    def pool_np(E, w, X, M):
        ww = w[X] * M
        return (E[X] * ww[..., None]).sum(1) / (ww.sum(1, keepdims=True) + 1e-9)
    S0 = pool_np(E0, st.w, X, Mk)
    W0 = np.linalg.lstsq(S0, T, rcond=None)[0].astype(np.float32)
    params = {"E": jnp.array(E0 @ W0), "logw": jnp.array(logw0)}

    def enc(p, X, M):
        ww = jnp.exp(p["logw"])[X] * M
        v = (p["E"][X] * ww[..., None]).sum(1) / (ww.sum(1, keepdims=True) + 1e-9)
        return v / (jnp.linalg.norm(v, axis=1, keepdims=True) + 1e-9)

    def loss(p, xb, mb, tb, pa=None, pam=None, pb=None, pbm=None):
        l = jnp.mean(1 - (enc(p, xb, mb) * tb).sum(1))
        if pa is not None:
            za, zb = enc(p, pa, pam), enc(p, pb, pbm)
            logits = za @ zb.T / 0.05
            lab = jnp.arange(za.shape[0])
            ce = -jnp.mean(jax.nn.log_softmax(logits, 1)[lab, lab]) - jnp.mean(jax.nn.log_softmax(logits, 0)[lab, lab])
            l = l + a.lam * ce / 2
        return l

    # Adam
    lr = a.lr
    m = jax.tree_util.tree_map(jnp.zeros_like, params); v = jax.tree_util.tree_map(jnp.zeros_like, params)
    if P is None:
        @jax.jit
        def step(p, m, v, t, xb, mb, tb):
            g = jax.grad(loss)(p, xb, mb, tb)
            m = jax.tree_util.tree_map(lambda m, g: 0.9 * m + 0.1 * g, m, g)
            v = jax.tree_util.tree_map(lambda v, g: 0.999 * v + 0.001 * g * g, v, g)
            p = jax.tree_util.tree_map(lambda p, m, v: p - lr * (m / (1 - 0.9 ** t)) / (jnp.sqrt(v / (1 - 0.999 ** t)) + 1e-8), p, m, v)
            return p, m, v
    else:
        @jax.jit
        def step(p, m, v, t, xb, mb, tb, pa, pam, pb, pbm):
            g = jax.grad(loss)(p, xb, mb, tb, pa, pam, pb, pbm)
            m = jax.tree_util.tree_map(lambda m, g: 0.9 * m + 0.1 * g, m, g)
            v = jax.tree_util.tree_map(lambda v, g: 0.999 * v + 0.001 * g * g, v, g)
            p = jax.tree_util.tree_map(lambda p, m, v: p - lr * (m / (1 - 0.9 ** t)) / (jnp.sqrt(v / (1 - 0.999 ** t)) + 1e-8), p, m, v)
            return p, m, v
    n = len(texts); bs = a.bs; t = 0; rng = np.random.default_rng(0)
    t0 = time.time()
    for ep in range(a.epochs):
        perm = rng.permutation(n)
        for s in range(0, n - bs + 1, bs):
            t += 1; b = perm[s:s + bs]
            if P is None:
                params, m, v = step(params, m, v, t, X[b], Mk[b], T[b])
            else:
                pb_ = rng.integers(0, len(P[0]), a.pbs)
                params, m, v = step(params, m, v, t, X[b], Mk[b], T[b], P[0][pb_], P[1][pb_], P[2][pb_], P[3][pb_])
        print(f"epoch {ep + 1}: loss {float(loss(params, X[:2048], Mk[:2048], T[:2048])):.4f}  ({time.time() - t0:.0f}s)", flush=True)
    out = os.path.join(DIST, a.name); os.makedirs(out, exist_ok=True)
    np.save(os.path.join(out, "E.npy"), np.asarray(params["E"], np.float32))
    np.save(os.path.join(out, "w.npy"), np.exp(np.asarray(params["logw"], np.float32)))
    open(os.path.join(out, "vocab.txt"), "w", encoding="utf-8").write("\n".join(st.vocab) + "\n")
    json.dump(vars(a), open(os.path.join(out, "meta.json"), "w"))
    print("saved", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--teacher", default="granite8")
    ap.add_argument("--vocab", default=BASE_VOCAB)
    ap.add_argument("--name", default="")
    ap.add_argument("--dim", type=int, default=256)
    ap.add_argument("--n_umls", type=int, default=20000)
    ap.add_argument("--n_defs", type=int, default=16000)
    ap.add_argument("--n_alias", type=int, default=4000)
    ap.add_argument("--n_pages", type=int, default=3000)
    ap.add_argument("--init", default="")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--bs", type=int, default=256)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--pairs", default="")
    ap.add_argument("--n_pairs", type=int, default=60000)
    ap.add_argument("--pbs", type=int, default=256)
    ap.add_argument("--lam", type=float, default=0.2)
    ap.add_argument("--library_until", default="")
    ap.add_argument("--lib_rep", type=int, default=20)
    a = ap.parse_args()
    {"vocab": build_vocab, "tokens": tokens_stage, "featurize": featurize, "train": train}[a.stage](a)
