"""Linking methods. Each returns an n x n similarity matrix over the given texts."""
import gzip, math, os, re
from collections import Counter
import numpy as np
from common import MODELS, OLD_MODELS, STOP, Lexicon, content_toks, toks


def l2n(X):
    return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)


# ================================================================== lexical
def tfidf_matrix(docs_tokens, sublinear=True, weights=None):
    """docs_tokens: list of token lists (may include concept tokens). Returns L2-normalised dense tf-idf rows."""
    df = Counter()
    for d in docs_tokens:
        df.update(set(d))
    vocab = {t: k for k, t in enumerate(df)}
    n = len(docs_tokens)
    idf = np.array([math.log((1 + n) / (1 + df[t])) + 1 for t in vocab])
    X = np.zeros((n, len(vocab)), np.float32)
    for i, d in enumerate(docs_tokens):
        for t, c in Counter(d).items():
            w = (1 + math.log(c)) if sublinear else c
            if weights and t in weights:
                w *= weights[t]
            X[i, vocab[t]] = w * idf[vocab[t]]
    return l2n(X)


def sim_tfidf(docs_tokens, **kw):
    X = tfidf_matrix(docs_tokens, **kw)
    return X @ X.T


def sim_bm25(docs_tokens, k1=1.2, b=0.75):
    n = len(docs_tokens)
    df = Counter()
    for d in docs_tokens:
        df.update(set(d))
    idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    avg = np.mean([len(d) for d in docs_tokens])
    tfs = [Counter(d) for d in docs_tokens]
    S = np.zeros((n, n))
    for i in range(n):
        q = set(docs_tokens[i])
        for j in range(n):
            L = len(docs_tokens[j]); s = 0.0
            for t in q:
                f = tfs[j].get(t, 0)
                if f:
                    s += idf[t] * f * (k1 + 1) / (f + k1 * (1 - b + b * L / avg))
            S[i, j] = s
    # normalise by self-score so rows are comparable across queries
    return S / (np.diag(S)[:, None] + 1e-9)


# ================================================================== fuzzy normalisation
class Fuzzy:
    """Map misrecognised tokens to known words: the library's own vocabulary first, then a medical dictionary,
    then a general word list (BERT/potion vocabulary)."""

    def __init__(self, corpus_tokens):
        from rapidfuzz import process, distance
        self.process, self.dist = process, distance.Levenshtein
        med = set()
        with gzip.open(os.path.join(MODELS, "cspell_med/package/dict/medicalterms-en.txt.gz"), "rt", encoding="utf-8") as f:
            for w in f:
                w = w.strip().lower()
                if w and not w.startswith("#"):
                    med.update(toks(w))
        gen = set()
        for w in open(os.path.join(OLD_MODELS, "potion/package/vocab.txt"), encoding="utf-8"):
            w = w.strip()
            if w and not w.startswith("##") and not w.startswith("[") and w.isalpha():
                gen.add(w.lower())
        lex = set()
        for k in Lexicon().terms:
            lex.update(k)
        df = Counter()
        for d in corpus_tokens:
            df.update(set(d))
        self.own = {t for t, c in df.items() if c >= 2}
        self.df = df
        self.known = med | gen | lex | self.own
        self.med, self.lex = med, lex
        self.known_list = sorted(self.known)
        self.cache = {}

    def fix(self, t):
        if t in self.known or len(t) < 4 or t.isdigit() or any(ch.isdigit() for ch in t):
            return [t]
        if t in self.cache:
            return self.cache[t]
        maxd = 1 if len(t) <= 7 else 2
        cands = self.process.extract(t, self.known_list, scorer=self.dist.distance, score_cutoff=maxd, limit=20)
        best = None
        if cands:
            def key(c):
                w, d, _ = c
                return (d, -(w in self.own) * self.df.get(w, 0), -(w in self.lex), -(w in self.med), abs(len(w) - len(t)))
            best = [min(cands, key=key)[0]]
        elif len(t) >= 7:  # merged words: split into two known words
            for k in range(3, len(t) - 2):
                if t[:k] in self.known and t[k:] in self.known:
                    best = [t[:k], t[k:]]; break
        res = best or [t]
        self.cache[t] = res
        return res

    def normalise(self, tokens):
        out, i = [], 0
        while i < len(tokens):
            t = tokens[i]
            if i + 1 < len(tokens) and t not in self.known:  # word broken across a line / split
                j = t + tokens[i + 1]
                if j in self.known and len(j) >= 5:
                    out.append(j); i += 2; continue
            out.extend(self.fix(t)); i += 1
        return out


# ================================================================== concept features
def concept_tokens(tokens, lex, parent_w=True, gate=2):
    got, par = lex.concepts(tokens, gate=gate)
    out = []
    for c, k in got.items():
        out += ["C:" + c] * k
    if parent_w:
        for c, k in par.items():
            out += ["P:" + c] * 1
    return out


def expand_text(text, lex, fuzzy=None, gate=2):
    """Append long names of matched concepts (and parents) to the text before embedding."""
    tk = toks(text)
    if fuzzy:
        tk = fuzzy.normalise(tk)
    got, par = lex.concepts(tk, gate=gate)
    names = [lex.names[c] for c in got] + [lex.names[c] for c in par if c not in got]
    return text + ("\n" + "; ".join(names) if names else "")


# ================================================================== embedders
class PotionWP:
    """potion-base-8M as shipped in the npm mirror (vocab.txt + safetensors)."""

    def __init__(self, d=os.path.join(OLD_MODELS, "potion/package")):
        from safetensors.numpy import load_file
        from tokenizers import Tokenizer, models, normalizers, pre_tokenizers
        self.E = load_file(os.path.join(d, "model.safetensors"))["embeddings"]
        vocab = {w.rstrip("\n"): i for i, w in enumerate(open(os.path.join(d, "vocab.txt"), encoding="utf-8"))}
        tok = Tokenizer(models.WordPiece(vocab, unk_token="[UNK]"))
        tok.normalizer = normalizers.BertNormalizer(lowercase=True)
        tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
        self.tok, self.unk = tok, vocab.get("[UNK]", -1)

    def encode(self, texts):
        out = np.zeros((len(texts), self.E.shape[1]), np.float32)
        for i, e in enumerate(self.tok.encode_batch(texts)):
            ids = [t for t in e.ids if t != self.unk][:512]
            if ids:
                out[i] = self.E[ids].mean(0)
        return l2n(out)


class M2V:
    def __init__(self, path):
        from model2vec import StaticModel
        self.m = StaticModel.from_pretrained(path)

    def encode(self, texts):
        return l2n(np.asarray(self.m.encode(texts), np.float32))


class Onnx:
    def __init__(self, path, tokjson, pooling, threads=4, maxlen=256, prefix=""):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        so = ort.SessionOptions(); so.intra_op_num_threads = threads; so.inter_op_num_threads = 1
        so.log_severity_level = 3
        self.s = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.s.get_inputs()}
        self.tok = Tokenizer.from_file(tokjson); self.tok.enable_truncation(maxlen); self.tok.no_padding()
        self.pooling, self.prefix = pooling, prefix

    def hidden(self, enc_ids):
        L = max(len(e) for e in enc_ids)
        ids = np.zeros((len(enc_ids), L), np.int64); am = np.zeros_like(ids)
        for i, e in enumerate(enc_ids):
            ids[i, :len(e)] = e; am[i, :len(e)] = 1
        feed = {"input_ids": ids, "attention_mask": am}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        return self.s.run(None, feed)[0], am

    def encode(self, texts, batch=16):
        texts = [self.prefix + t for t in texts]
        outs = []
        for s in range(0, len(texts), batch):
            enc = [e.ids for e in self.tok.encode_batch(texts[s:s + batch])]
            h, am = self.hidden(enc)
            v = h[:, 0] if self.pooling == "cls" else (h * am[..., None]).sum(1) / am.sum(1, keepdims=True)
            outs.append(v)
        return l2n(np.vstack(outs).astype(np.float32))


class SciVec:
    """scispaCy en_core_sci_md word vectors (50k x 200, trained on biomedical text), IDF-weighted mean."""

    def __init__(self):
        from spacy.vocab import Vocab
        d = os.path.join(MODELS, "scimd/en_core_sci_md-0.5.4/en_core_sci_md/en_core_sci_md-0.5.4/vocab")
        self.v = Vocab().from_disk(d)

    def encode(self, texts):
        tk = [content_toks(t) for t in texts]
        df = Counter()
        for d in tk:
            df.update(set(d))
        n = len(texts)
        out = np.zeros((n, self.v.vectors.shape[1]), np.float32)
        for i, d in enumerate(tk):
            acc, w = 0, 0
            for t in d:
                if self.v.has_vector(t):
                    idf = math.log((1 + n) / (1 + df[t])) + 1
                    acc = acc + idf * self.v.get_vector(t); w += idf
            if w:
                out[i] = acc / w
        return l2n(out)


def make_embedder(name):
    M = OLD_MODELS
    if name == "potion8":
        return PotionWP()
    if name == "potion32":
        return M2V(os.path.join(MODELS, "potion32/package/models"))
    if name == "minilm":
        return Onnx(os.path.join(M, "minilm/onnx/model.onnx"), os.path.join(M, "minilm/onnx/tokenizer.json"), "mean")
    if name == "minilm8":
        return Onnx(os.path.join(M, "minilm/onnx/model_int8.onnx"), os.path.join(M, "minilm/onnx/tokenizer.json"), "mean")
    if name == "bge8":
        return Onnx(os.path.join(M, "bge/package/bge-small-en-v1.5-q8.onnx"), os.path.join(M, "bge/package/bge-small-en-v1.5-tokenizer.json"), "cls")
    if name == "granite8":
        return Onnx(os.path.join(MODELS, "granite/package/model.onnx"), os.path.join(MODELS, "granite/package/tokenizer.json"), "cls")
    if name == "scimd":
        return SciVec()
    idf = name.endswith("::idf"); name = name.replace("::idf", "")
    if os.path.isdir(name) and os.path.exists(os.path.join(name, "E.npy")):
        from distill import Student
        return Student(name, runtime_idf=idf)
    if os.path.isdir(name):
        return M2V(name)
    raise SystemExit("unknown embedder " + name)


CENTER = True  # subtract the library's mean vector before cosine (removes the shared "this is a note" direction)


def sim_embed(emb, texts):
    X = emb.encode(texts)
    if CENTER:
        X = l2n(X - X.mean(0))
    return X @ X.T, X


def sim_blocks(emb, texts, page_X, min_tokens=3):
    """Line-level: best match of any line of page i against page j (helps mixed bullet-journal pages)."""
    n = len(texts)
    S = np.full((n, n), -1.0, np.float32)
    mu = emb.encode(texts).mean(0) if CENTER else 0
    for i, t in enumerate(texts):
        lines = [l for l in t.split("\n") if len(content_toks(l)) >= min_tokens]
        if len(lines) < 2:
            continue
        L = emb.encode(lines)
        if CENTER:
            L = l2n(L - mu)
        S[i] = (L @ page_X.T).max(0)
    return S
