564 pages, mean 25 words/page

| step | x86 1 thread, ms/page | note |
|---|---|---|
| fuzzy vocabulary load | — | 112,648 known words, +22 MB RSS in Python |
| fuzzy normalise (cold cache, rapidfuzz scan) | 0.01 | brute-force scan per unknown token; a trigram index in C is far cheaper |
| fuzzy normalise (warm cache) | 0.009 | |
| lexicon concept match | 0.014 | greedy n-gram hash lookups |
| potion8 encode (HF tokenizers + numpy mean) | 0.030 | |
| potion-32M encode, model2vec-rs (Rust) | 0.002 | native code: the closest proxy for a C/Rust helper |
| minilm8 encode, 1 thread(s), batch 1 | 4.3 | |
| minilm8 encode, 4 thread(s), batch 1 | 2.8 | |
| bge8 encode, 1 thread(s), batch 1 | 19.2 | |
| bge8 encode, 4 thread(s), batch 1 | 7.8 | |
| granite8 encode, 1 thread(s), batch 1 | 12.5 | |
| granite8 encode, 4 thread(s), batch 1 | 7.5 | |
| top-10 neighbours over 1,000 pages, 256-d f32 | 0.018 (per query) | |
| same, int8 vectors | 0.127 (per query) | 0.3 MB |
| top-10 neighbours over 5,000 pages, 256-d f32 | 0.197 (per query) | |
| same, int8 vectors | 0.868 (per query) | 1.3 MB |
| top-10 neighbours over 20,000 pages, 256-d f32 | 0.754 (per query) | |
| same, int8 vectors | 3.427 (per query) | 5.1 MB |

peak RSS 451 MB
