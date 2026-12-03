# Benchmarks: notebook intelligence on the Paper Pro

Raw results are in `results/`, scripts beside this file. **No code ran on the tablet.** A53 figures are x86 timings scaled by 6× (central) to 9× (pessimistic). The factor comes from 7-Zip, OpenBenchmarking Perl and an instruction-count/IPC model; see `04-architecture.md` §2 for the reasoning. SIMD-heavy work (ONNX, llama.cpp) uses published ARM numbers instead.

The synthetic corpus (`gen_corpus.py`) is 500 / 5,000 / 20,000 pages: 40% clinical shorthand, 15% each reading notes, meetings, to-do lists and journal, with 8% (or 20%) per-word recognition noise. It is template text with clean topic separation, so it is right for **timing and sizing**, and it flatters every **quality** number.

**Schema caveat.** The generator's FTS table indexes `wordStrokes` and `authorMap`, but on the real tablet both are `UNINDEXED`. The sizes below are therefore about twice what the real index would be.

## Headline numbers (20k pages; A53 estimated)

| Operation | x86 measured | A53 estimate |
|---|---|---|
| Native FTS5, rare term, bm25 top 20 + snippet | 0.42 ms | 2.5–4 ms |
| Native FTS5, common term (`plan`, 8,887 hits) | 4.5 ms | 27–41 ms |
| Native FTS5, 2-letter prefix (`re*`) | 27 ms | **164–246 ms** (require ≥ 3 letters) |
| Snapshot of a 118 MB db via backup API, 256-page steps | 222 ms | 1.3–2 s, lock held about 6–9 ms per step |
| Build derived index (clean word FTS + trigram + vocabulary) | 3.6 s | 21–32 s |
| Incremental update, 50 pages | 10 ms | about 60–90 ms |
| Fuzzy query (Levenshtein over vocabulary trigrams) | 0.7–1.2 ms | 4–11 ms |
| potion-base-8M embeddings, whole library | 2.5 s | 15–40 s |
| Brute-force nearest neighbours, 20k × 256 f32 | 0.65 ms | 7–15 ms |
| Related pages for one page (TF-IDF cosine) | 5.8 ms | 35–50 ms |
| Local 0.6B LLM title + abstract | — | 20–35 s per page, **poor quality** |

Memory: SQLite queries peak at 8 MB RSS; the index build at 18 MB; potion at about 40 MB.

## Recall under recognition noise (34 domain terms, 5k pages)

| Method | 8% noise | 20% noise |
|---|---|---|
| Native exact | 0.952 | 0.869 |
| Native prefix | 0.966 | 0.895 |
| **Fuzzy (edit distance 1 for 4–7 letters, 2 for 8+)** | **0.991** | **0.975** |

The native tokenizer keeps punctuation inside tokens, so `troponin,` and `troponin` are different terms. A derived index with a clean tokenizer fixes this.

## Semantic retrieval (14 paraphrase queries whose words rarely occur in the targets)

| Retriever | P@10 | Speed on A53 (4 cores) |
|---|---|---|
| FTS bm25 | 0.21 | instant |
| potion-base-8M (static) | 0.75 | 500–1,500 pages/s |
| MiniLM-L6 int8 | 0.86 | 3–4 pages/s |
| bge-small int8 | 0.89 | 1–2 pages/s |

Hybrid reciprocal-rank fusion scored *worse* than semantic alone on paraphrases, because the lexical results are noise there. Fuse only when lexical has real hits.

## Small LLMs

Qwen3-0.6B at Q4 (measured on x86, estimated 5–8 tokens/s generation on the tablet): titles were sometimes usable; 7 of 9 abstracts were meta-commentary; task extraction returned nothing every time, even for an explicit list. **Sub-1B models on the device are not good enough for summaries or tasks.**

## Energy

About 1 W awake baseline plus about 1.5 W with all four cores busy (Toradex i.MX8MM measurements). Battery about 19.4 Wh.

| Job | Time | Battery |
|---|---|---|
| Nightly snapshot + incremental index + statistics + potion, 50 new pages | < 10 s | < 0.1% |
| Full rebuild of everything at 20k pages | 1–2 min | < 0.5% |
| 0.6B LLM titles and abstracts, 50 pages | 17–30 min | 4–7% |

## The ARM helper

`c/ftsbench.c` builds into a 1.5 MB static aarch64 binary (SQLite amalgamation with FTS5, musl, `zig cc`). It returned identical row counts to x86 under qemu. It does not depend on the tablet's own libsqlite or glibc, so it survives firmware updates. Modes: `snapshot`, `query`, `build`, `dquery`. Running it on a copy of the real db is the first on-device step, and needs Dakota's go-ahead.
